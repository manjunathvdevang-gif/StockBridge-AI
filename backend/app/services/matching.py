"""Product resolution using customer aliases, exact SKU/name, and RapidFuzz."""
import re
from dataclasses import dataclass

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from ..models import CustomerAlias, Product


@dataclass
class MatchCandidate:
    product: Product
    score: float
    source: str


@dataclass
class MatchResult:
    matched: Product | None
    confidence: float
    alias_used: str
    ambiguous: bool
    candidates: list[MatchCandidate]
    note: str | None = None


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _singular_variants(text: str) -> list[str]:
    base = _norm(text)
    variants = [base]
    if base.endswith("s") and len(base) > 3:
        variants.append(base[:-1])
    else:
        variants.append(f"{base}s")
    return variants


def resolve_product(
    db: Session,
    shop_id: int,
    customer_id: int | None,
    product_text: str,
) -> MatchResult:
    query = _norm(product_text)
    variants = _singular_variants(query)
    products = db.query(Product).filter(Product.shop_id == shop_id).all()
    if not products:
        return MatchResult(
            matched=None,
            confidence=0.0,
            alias_used="No products in catalogue",
            ambiguous=True,
            candidates=[],
            note="Catalogue is empty",
        )

    # 1. Customer-specific alias memory
    if customer_id is not None:
        aliases = (
            db.query(CustomerAlias)
            .filter(CustomerAlias.customer_id == customer_id)
            .all()
        )
        for ca in aliases:
            if _norm(ca.alias_text) in variants:
                prod = next((p for p in products if p.id == ca.product_id), None)
                if prod:
                    return MatchResult(
                        matched=prod,
                        confidence=0.98,
                        alias_used=f'"{product_text}" → Buyer Alias Memory',
                        ambiguous=False,
                        candidates=[MatchCandidate(product=prod, score=98.0, source="customer_alias")],
                    )

    # 2. Exact SKU matching
    for prod in products:
        if prod.sku_code.lower() == query:
            return MatchResult(
                matched=prod,
                confidence=0.99,
                alias_used=f'"{product_text}" → Exact SKU match',
                ambiguous=False,
                candidates=[MatchCandidate(product=prod, score=99.0, source="exact_sku")],
            )

    # 3. Exact product name or exact product alias matching
    for prod in products:
        if prod.name.lower() == query:
            return MatchResult(
                matched=prod,
                confidence=0.98,
                alias_used=f'"{product_text}" → Exact product name',
                ambiguous=False,
                candidates=[MatchCandidate(product=prod, score=98.0, source="exact_name")],
            )
    for prod in products:
        prod_aliases = [_norm(a) for a in (prod.aliases_json or [])]
        if any(v in prod_aliases for v in variants):
            return MatchResult(
                matched=prod,
                confidence=0.95,
                alias_used=f'"{product_text}" → Catalogue Alias',
                ambiguous=False,
                candidates=[MatchCandidate(product=prod, score=95.0, source="product_alias")],
            )

    # 4. RapidFuzz similarity matching across name, SKU, and aliases
    scored: list[MatchCandidate] = []
    for prod in products:
        targets = [prod.name, prod.sku_code, *(prod.aliases_json or [])]
        best = 0.0
        for target in targets:
            t_norm = _norm(target)
            s1 = fuzz.WRatio(query, t_norm)
            s2 = fuzz.token_set_ratio(query, t_norm)
            best = max(best, float(s1), float(s2))
        scored.append(MatchCandidate(product=prod, score=round(best, 1), source="rapidfuzz"))

    scored.sort(key=lambda c: c.score, reverse=True)
    top3 = scored[:3]
    best_cand = top3[0]
    second_score = top3[1].score if len(top3) > 1 else 0.0

    # Do not silently commit uncertain or near-tie matches
    is_close_tie = len(top3) > 1 and (best_cand.score - second_score) < 6.0 and best_cand.score < 92.0
    if best_cand.score >= 80.0 and not is_close_tie:
        return MatchResult(
            matched=best_cand.product,
            confidence=round(min(0.94, best_cand.score / 100.0), 2),
            alias_used=f'"{product_text}" → RapidFuzz ({best_cand.score:.0f}%)',
            ambiguous=False,
            candidates=top3,
        )

    cand_names = ", ".join(f"{c.product.sku_code} ({c.score:.0f}%)" for c in top3)
    return MatchResult(
        matched=best_cand.product if best_cand.score >= 55.0 else None,
        confidence=round(best_cand.score / 100.0, 2),
        alias_used=f'"{product_text}" → Ambiguous match',
        ambiguous=True,
        candidates=top3,
        note=f"Confirm SKU before loading. Top 3 candidates: {cand_names}",
    )


def save_customer_alias(
    db: Session,
    shop_id: int,
    customer_id: int,
    alias_text: str,
    product_id: int,
) -> CustomerAlias:
    norm_alias = _norm(alias_text)
    existing = (
        db.query(CustomerAlias)
        .filter(
            CustomerAlias.customer_id == customer_id,
            CustomerAlias.alias_text == norm_alias,
        )
        .first()
    )
    if existing:
        existing.product_id = product_id
        existing.usage_count += 1
        db.flush()
        return existing

    alias = CustomerAlias(
        shop_id=shop_id,
        customer_id=customer_id,
        alias_text=norm_alias,
        product_id=product_id,
        usage_count=1,
    )
    db.add(alias)
    db.flush()
    return alias
