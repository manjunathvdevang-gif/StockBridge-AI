"""Deterministic AI Fulfilment Planner (up to 3 scored plans)."""
from sqlalchemy.orm import Session

from ..models import OrderItem, Product
from .credit import CreditEvaluation
from .inventory import available_stock


def _avg_margin_pct(items: list[OrderItem], products_by_id: dict[int, Product], qty_map: dict[str, int]) -> float:
    total_rev = 0
    weighted_margin = 0
    for it in items:
        q = max(0, qty_map.get(it.item_code, 0))
        if q == 0:
            continue
        rev = q * int(it.unit_price_paise)
        prod = products_by_id.get(it.product_id) if it.product_id else None
        margin_bps = int(prod.margin_bps) if prod else 1800
        total_rev += rev
        weighted_margin += rev * margin_bps
    if total_rev == 0:
        return 0.0
    return round((weighted_margin / total_rev) / 100.0, 1)


def generate_fulfilment_plans(
    db: Session,
    items: list[OrderItem],
    credit: CreditEvaluation,
    order_code: str,
) -> list[dict]:
    products_by_id: dict[int, Product] = {}
    avail_map: dict[str, int] = {}
    shortage_map: dict[str, int] = {}
    sub_candidates: list[tuple[OrderItem, Product, int]] = []

    for it in items:
        prod = db.query(Product).filter(Product.id == it.product_id).first() if it.product_id else None
        if prod:
            products_by_id[prod.id] = prod
            avail = available_stock(prod)
        else:
            avail = 0
        avail_map[it.item_code] = avail
        ship_now = min(it.qty_requested, avail)
        short = max(0, it.qty_requested - ship_now)
        shortage_map[it.item_code] = short
        if short > 0 and prod and prod.substitute_sku_code:
            sub = db.query(Product).filter(Product.sku_code == prod.substitute_sku_code).first()
            if sub and available_stock(sub) >= short:
                sub_candidates.append((it, sub, short))

    has_shortage = any(v > 0 for v in shortage_map.values())
    partial_qtys = {it.item_code: min(it.qty_requested, avail_map[it.item_code]) for it in items}
    full_qtys = {it.item_code: it.qty_requested for it in items}
    hold_qtys = {it.item_code: 0 for it in items}

    plans: list[dict] = []

    if has_shortage or credit.risk_flag == "risk":
        # Plan A: Partial fulfilment today + credit guard if needed
        disc_a = 2 if credit.risk_flag != "risk" else 0
        if has_shortage:
            title_a = "Partial Fulfilment Today + Khata Guard" if credit.risk_flag == "risk" else "Partial Fulfilment Today (Zero Delay)"
            summary_a = (
                f"Dispatch available stock ({sum(partial_qtys.values())} units) immediately; "
                + ("collect partial UPI settlement on delivery." if credit.risk_flag == "risk" else "deliver shortage upon restock.")
            )
            steps_a = [
                {"label": "Reserve Stock", "detail": f"Lock {sum(partial_qtys.values())} available units safely"},
                {"label": "Credit Guard" if credit.risk_flag == "risk" else "Shortage Track",
                 "detail": "Request partial UPI clearance on delivery" if credit.risk_flag == "risk" else f"{sum(shortage_map.values())} units backordered"},
            ]
        else:
            title_a = "UPI Advance Release (Overdue Settlement)"
            summary_a = "All requested stock is available; gate loading on partial UPI clearance of overdue Khata."
            steps_a = [
                {"label": "Reserve Stock", "detail": f"Lock {sum(full_qtys.values())} units pending UPI"},
                {"label": "Credit Guard", "detail": "Send UPI collection link before dispatch"},
            ]

        qty_a = partial_qtys if has_shortage else full_qtys
        plans.append({
            "id": f"PLN-{order_code}-A",
            "code": "A",
            "plan_type": "partial" if has_shortage else "advance_gate",
            "title": title_a,
            "summary": summary_a,
            "steps": steps_a,
            "margin_pct": _avg_margin_pct(items, products_by_id, qty_a),
            "delay_days": 0,
            "credit_risk": "medium" if credit.risk_flag == "risk" else "low",
            "score": 92 if sum(qty_a.values()) > 0 else 70,
            "proposed_quantities": qty_a,
            "suggested_discount_pct": disc_a,
        })

        # Plan B: Split dispatch + Supplier Restock PO (or Capped trial if no shortage)
        if has_shortage:
            short_items_desc = ", ".join(
                f"{shortage_map[it.item_code]} {it.sku_code}" for it in items if shortage_map[it.item_code] > 0
            )
            plans.append({
                "id": f"PLN-{order_code}-B",
                "code": "B",
                "plan_type": "restock",
                "title": "Split Dispatch + 24h Supplier Restock PO",
                "summary": f"Ship {sum(partial_qtys.values())} available units now and raise supplier PO for {short_items_desc} (+1 day).",
                "steps": [
                    {"label": "Partial Dispatch", "detail": f"Reserve {sum(partial_qtys.values())} units now"},
                    {"label": "Restock PO", "detail": f"Auto-raise supplier request for {short_items_desc}"},
                ],
                "margin_pct": max(0.0, round(_avg_margin_pct(items, products_by_id, full_qtys) - 1.2, 1)),
                "delay_days": 1,
                "credit_risk": "medium" if credit.risk_flag != "ok" else "low",
                "score": 85,
                "proposed_quantities": full_qtys,
                "suggested_discount_pct": 0,
            })
        else:
            capped_qtys = {it.item_code: max(1, it.qty_requested // 2) for it in items}
            plans.append({
                "id": f"PLN-{order_code}-B",
                "code": "B",
                "plan_type": "capped",
                "title": "Capped 50% Trial Dispatch",
                "summary": f"Release {sum(capped_qtys.values())} units on immediate terms while holding remainder.",
                "steps": [
                    {"label": "Cap Qty", "detail": f"Reserve {sum(capped_qtys.values())} units"},
                    {"label": "Credit Cap", "detail": "Limit additional Khata exposure"},
                ],
                "margin_pct": _avg_margin_pct(items, products_by_id, capped_qtys),
                "delay_days": 1,
                "credit_risk": "medium",
                "score": 80,
                "proposed_quantities": capped_qtys,
                "suggested_discount_pct": 0,
            })

        # Plan C: Brand substitution if available, else Hold Order
        if sub_candidates:
            sub_desc = ", ".join(f"{qty} {sub.sku_code}" for _, sub, qty in sub_candidates)
            plans.append({
                "id": f"PLN-{order_code}-C",
                "code": "C",
                "plan_type": "substitute",
                "title": f"Approved Brand Substitution ({sub_candidates[0][1].sku_code})",
                "summary": f"Fulfil full order tomorrow using {sub_desc} from warehouse stock.",
                "steps": [
                    {"label": "Substitute Stock", "detail": f"Use {sub_desc} for shortage"},
                    {"label": "Advance Gate", "detail": "Confirm brand swap & terms with buyer"},
                ],
                "margin_pct": max(0.0, round(_avg_margin_pct(items, products_by_id, full_qtys) - 1.5, 1)),
                "delay_days": 0,
                "credit_risk": "low" if credit.risk_flag != "risk" else "medium",
                "score": 79,
                "proposed_quantities": full_qtys,
                "suggested_discount_pct": 1,
            })
        else:
            plans.append({
                "id": f"PLN-{order_code}-C",
                "code": "C",
                "plan_type": "hold",
                "title": "Hold Order Pending Owner Settlement",
                "summary": "Zero credit or stock exposure until owner reviews Khata and restock ETA.",
                "steps": [
                    {"label": "Hold Order", "detail": "No stock locked; notify buyer"},
                ],
                "margin_pct": 0.0,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 55,
                "proposed_quantities": hold_qtys,
                "suggested_discount_pct": 0,
            })
    else:
        # Healthy stock & healthy credit -> 3 commercial fulfilment options
        base_margin = _avg_margin_pct(items, products_by_id, full_qtys)
        plans = [
            {
                "id": f"PLN-{order_code}-A",
                "code": "A",
                "plan_type": "full",
                "title": "Full Express Dispatch (3% Trade Discount)",
                "summary": f"Reserve all {sum(full_qtys.values())} units for priority delivery.",
                "steps": [{"label": "Reserve All", "detail": f"{sum(full_qtys.values())} units locked atomically"}],
                "margin_pct": max(0.0, round(base_margin - 2.0, 1)),
                "delay_days": 0,
                "credit_risk": "low",
                "score": 98,
                "proposed_quantities": full_qtys,
                "suggested_discount_pct": 3,
            },
            {
                "id": f"PLN-{order_code}-B",
                "code": "B",
                "plan_type": "upi_discount",
                "title": "Cash-Discount UPI Settlement (4% Off)",
                "summary": "Extra 1% trade discount for instant UPI clearance upon dispatch.",
                "steps": [{"label": "UPI Link", "detail": "Include instant UPI payment QR on quotation"}],
                "margin_pct": max(0.0, round(base_margin - 3.0, 1)),
                "delay_days": 0,
                "credit_risk": "low",
                "score": 89,
                "proposed_quantities": full_qtys,
                "suggested_discount_pct": 4,
            },
            {
                "id": f"PLN-{order_code}-C",
                "code": "C",
                "plan_type": "standard_credit",
                "title": "Standard Credit Terms (No Discount)",
                "summary": "Full list pricing posted to 30-day Khata ledger.",
                "steps": [{"label": "Ledger Debit", "detail": "Post exact invoice debit to Khata"}],
                "margin_pct": base_margin,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 83,
                "proposed_quantities": full_qtys,
                "suggested_discount_pct": 0,
            },
        ]

    return plans
