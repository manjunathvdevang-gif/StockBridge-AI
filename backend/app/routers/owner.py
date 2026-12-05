"""Authenticated Owner & Staff Portal APIs with strict role separation."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..core.security import require_roles
from ..database import get_db
from ..models import Customer, CustomerAlias, Order, OrderItem, Product, Shop, SupplierRequest, User
from ..schemas.api import (
    AliasCreateIn,
    CustomerOut,
    ItemResolveIn,
    OwnerPolicyUpdateIn,
    ReminderDraftOut,
    SupplierRequestUpdateIn,
)
from ..schemas.frontend_compat import ApprovePayloadIn, OrderOut, ProductOut, ProductUpsertIn
from ..services.execution import execute_order_action, serialize_order, serialize_product
from ..services.inventory import available_stock
from ..services.khata import build_customer_out, generate_reminder_draft
from ..services.matching import save_customer_alias
from ..utils.money import inr_to_paise, pct_to_bps

router = APIRouter(prefix="/api/owner", tags=["Owner Portal"])


@router.get("/orders", response_model=list[OrderOut])
def owner_orders_inbox(
    status_filter: str | None = Query(default=None, alias="status"),
    q: str | None = Query(default=None),
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    query = db.query(Order).filter(Order.shop_id == current_user.shop_id)
    if status_filter and status_filter != "all":
        query = query.filter(Order.status == status_filter)
    orders = query.order_by(Order.created_at.desc(), Order.id.asc()).all()
    if q:
        ql = q.strip().lower()
        orders = [
            o for o in orders
            if ql in o.order_code.lower()
            or ql in o.customer.name.lower()
            or ql in o.raw_message.lower()
        ]
    return [serialize_order(db, o) for o in orders]


@router.get("/orders/{order_code}")
def owner_order_detail(
    order_code: str,
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    order = db.query(Order).filter(Order.order_code == order_code, Order.shop_id == current_user.shop_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    out = serialize_order(db, order).model_dump()
    out["item_candidates"] = {
        it.item_code: (it.candidates_json or []) for it in order.items
    }
    return out


@router.post("/orders/{order_code}/approve", response_model=OrderOut)
def owner_approve_order(
    order_code: str,
    payload: ApprovePayloadIn,
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    order = execute_order_action(db, order_code=order_code, payload=payload, actor_user_id=current_user.id)
    return serialize_order(db, order)


@router.post("/orders/{order_code}/items/{item_code}/resolve")
def owner_resolve_item_sku(
    order_code: str,
    item_code: str,
    payload: ItemResolveIn,
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    order = db.query(Order).filter(Order.order_code == order_code, Order.shop_id == current_user.shop_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    item = db.query(OrderItem).filter(OrderItem.order_id == order.id, OrderItem.item_code == item_code).first()
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order item not found")
    prod = db.query(Product).filter(Product.sku_code == payload.sku_code, Product.shop_id == current_user.shop_id).first()
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product SKU not found")

    item.product_id = prod.id
    item.sku_code = prod.sku_code
    item.matched_name = prod.name
    item.unit_price_paise = prod.unit_price_paise
    item.gst_rate_bps = prod.gst_rate_bps
    item.ambiguous = False
    item.confidence_bps = 10000
    item.alias_used = f"Owner resolved → {prod.sku_code}"
    item.note = None

    if payload.save_alias:
        # Extract raw phrase without leading quantity
        phrase = item.sku_text
        parts = phrase.split(" ", 1)
        if len(parts) == 2 and parts[0].isdigit():
            phrase = parts[1]
        save_customer_alias(db, current_user.shop_id, order.customer_id, phrase, prod.id)

    db.commit()
    db.refresh(order)
    return serialize_order(db, order)


@router.get("/inventory")
def owner_inventory(
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    products = db.query(Product).filter(Product.shop_id == current_user.shop_id).order_by(Product.id.asc()).all()
    results = []
    for p in products:
        avail = available_stock(p)
        row = serialize_product(p).model_dump()
        row["available_stock"] = avail
        row["low_stock"] = avail <= p.reorder_level
        results.append(row)
    return results


@router.post("/inventory", response_model=ProductOut)
def owner_upsert_inventory(
    payload: ProductUpsertIn,
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    if payload.stock_reserved > payload.stock_on_hand:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reserved cannot exceed stock on hand")

    existing = (
        db.query(Product)
        .filter(
            Product.shop_id == current_user.shop_id,
            or_(Product.product_code == payload.id, Product.sku_code == payload.sku_code),
        )
        .first()
    )
    if existing:
        existing.name = payload.name
        existing.category = payload.category
        existing.aliases_json = payload.aliases
        existing.unit_price_paise = inr_to_paise(payload.unit_price)
        existing.gst_rate_bps = pct_to_bps(payload.gst_rate)
        existing.stock_on_hand = payload.stock_on_hand
        existing.stock_reserved = payload.stock_reserved
        existing.reorder_level = payload.reorder_level
        existing.margin_bps = pct_to_bps(payload.margin_pct)
        db.commit()
        db.refresh(existing)
        return serialize_product(existing)

    next_num = 101 + db.query(Product).count()
    code = f"PRD-{next_num}"
    while db.query(Product).filter(Product.product_code == code).first():
        next_num += 1
        code = f"PRD-{next_num}"

    prod = Product(
        shop_id=current_user.shop_id,
        product_code=code,
        sku_code=payload.sku_code,
        name=payload.name,
        category=payload.category,
        aliases_json=payload.aliases,
        unit_price_paise=inr_to_paise(payload.unit_price),
        gst_rate_bps=pct_to_bps(payload.gst_rate),
        stock_on_hand=payload.stock_on_hand,
        stock_reserved=payload.stock_reserved,
        reorder_level=payload.reorder_level,
        margin_bps=pct_to_bps(payload.margin_pct),
    )
    db.add(prod)
    db.commit()
    db.refresh(prod)
    return serialize_product(prod)


@router.get("/customers", response_model=list[CustomerOut])
def owner_customers(
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == current_user.shop_id).first()
    customers = db.query(Customer).filter(Customer.shop_id == current_user.shop_id).all()
    return [build_customer_out(db, c, shop) for c in customers]


@router.get("/customers/overdue", response_model=list[CustomerOut])
def owner_overdue_customers(
    min_days: int = Query(default=30, ge=0),
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == current_user.shop_id).first()
    customers = (
        db.query(Customer)
        .filter(Customer.shop_id == current_user.shop_id, Customer.overdue_days >= min_days)
        .order_by(Customer.overdue_days.desc())
        .all()
    )
    return [build_customer_out(db, c, shop) for c in customers]


@router.post("/customers/{customer_code}/reminder-draft", response_model=ReminderDraftOut)
def owner_reminder_draft(
    customer_code: str,
    lang: str | None = Query(default=None),
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == current_user.shop_id).first()
    customer = db.query(Customer).filter(Customer.customer_code == customer_code).first()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return generate_reminder_draft(db, customer, shop, lang_override=lang)


@router.get("/aliases")
def list_aliases(
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    rows = db.query(CustomerAlias).filter(CustomerAlias.shop_id == current_user.shop_id).all()
    return [
        {
            "id": r.id,
            "customer_code": r.customer.customer_code,
            "alias_text": r.alias_text,
            "sku_code": r.product.sku_code,
            "product_name": r.product.name,
            "usage_count": r.usage_count,
        }
        for r in rows
    ]


@router.post("/aliases")
def create_or_update_alias(
    payload: AliasCreateIn,
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    customer = db.query(Customer).filter(Customer.customer_code == payload.customer_code).first()
    prod = db.query(Product).filter(Product.sku_code == payload.sku_code).first()
    if not customer or not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer or product not found")
    alias = save_customer_alias(db, current_user.shop_id, customer.id, payload.alias_text, prod.id)
    db.commit()
    return {
        "id": alias.id,
        "customer_code": customer.customer_code,
        "alias_text": alias.alias_text,
        "sku_code": prod.sku_code,
        "usage_count": alias.usage_count,
    }


@router.get("/supplier-requests")
def list_supplier_requests(
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    reqs = (
        db.query(SupplierRequest)
        .filter(SupplierRequest.shop_id == current_user.shop_id)
        .order_by(SupplierRequest.created_at.desc())
        .all()
    )
    return [
        {
            "request_code": r.request_code,
            "sku_code": r.sku_code,
            "product_name": r.product_name,
            "qty_requested": r.qty_requested,
            "status": r.status,
            "supplier_name": r.supplier_name,
            "eta_days": r.eta_days,
            "created_at": r.created_at.isoformat(),
        }
        for r in reqs
    ]


@router.patch("/supplier-requests/{request_code}")
def update_supplier_request(
    request_code: str,
    payload: SupplierRequestUpdateIn,
    current_user: User = Depends(require_roles("owner", "staff")),
    db: Session = Depends(get_db),
):
    req = db.query(SupplierRequest).filter(SupplierRequest.request_code == request_code).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supplier request not found")
    req.status = payload.status
    db.commit()
    return {"request_code": req.request_code, "status": req.status}


@router.patch("/policy")
def update_owner_credit_policy(
    payload: OwnerPolicyUpdateIn,
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == current_user.shop_id).first()
    shop.overdue_threshold_days = payload.overdue_threshold_days
    shop.auto_reject_overdue = payload.auto_reject_overdue
    db.commit()
    return {
        "overdue_threshold_days": shop.overdue_threshold_days,
        "auto_reject_overdue": shop.auto_reject_overdue,
    }
