"""Authenticated Customer Portal APIs with strict customer isolation."""
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..ai.gemini_client import transcribe_audio_with_gemini
from ..core.security import require_roles
from ..database import get_db
from ..models import Customer, Order, Payment, Product, Quotation, Shop, User
from ..schemas.api import CartOrderIn, CustomerOut, KhataDetailOut, TextEnquiryIn
from ..schemas.frontend_compat import OrderOut, ProductOut, VoiceOut
from ..services.execution import create_enquiry_order, serialize_order, serialize_product
from ..services.inventory import available_stock
from ..services.khata import build_customer_out, build_khata_detail
from ..services.quotation import serialize_quotation
from ..utils.money import paise_to_inr

router = APIRouter(prefix="/api/customer", tags=["Customer Portal"])


def _get_customer_for_user(db: Session, user: User) -> tuple[Shop, Customer]:
    if not user.customer_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No customer profile linked to this account")
    customer = db.query(Customer).filter(Customer.id == user.customer_id).first()
    shop = db.query(Shop).filter(Shop.id == user.shop_id).first()
    if not customer or not shop:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer profile not found")
    return shop, customer


@router.get("/profile", response_model=CustomerOut)
def customer_profile(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    shop, customer = _get_customer_for_user(db, current_user)
    return build_customer_out(db, customer, shop)


@router.get("/products", response_model=list[ProductOut])
def browse_products(
    q: str | None = Query(default=None),
    category: str | None = Query(default=None),
    current_user: User = Depends(require_roles("customer", "owner", "staff")),
    db: Session = Depends(get_db),
):
    query = db.query(Product).filter(Product.shop_id == current_user.shop_id)
    if category:
        query = query.filter(Product.category.ilike(category))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Product.name.ilike(like), Product.sku_code.ilike(like), Product.category.ilike(like)))
    products = query.order_by(Product.id.asc()).all()
    if q:
        q_low = q.strip().lower()
        all_shop_products = db.query(Product).filter(Product.shop_id == current_user.shop_id).all()
        alias_hits = [
            p for p in all_shop_products
            if p not in products and any(q_low in a.lower() for a in (p.aliases_json or []))
        ]
        products = products + alias_hits
    return [serialize_product(p) for p in products]


@router.get("/products/{sku_or_code}")
def product_detail(
    sku_or_code: str,
    current_user: User = Depends(require_roles("customer", "owner", "staff")),
    db: Session = Depends(get_db),
):
    prod = (
        db.query(Product)
        .filter(
            Product.shop_id == current_user.shop_id,
            or_(Product.sku_code == sku_or_code, Product.product_code == sku_or_code),
        )
        .first()
    )
    if not prod:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    data = serialize_product(prod).model_dump()
    data["available_stock"] = available_stock(prod)
    return data


@router.post("/enquiries")
def submit_text_enquiry(
    payload: TextEnquiryIn,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    shop, customer = _get_customer_for_user(db, current_user)
    if payload.customer_code and payload.customer_code != customer.customer_code:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot submit enquiry on behalf of another customer",
        )
    order = create_enquiry_order(
        db=db,
        shop=shop,
        customer=customer,
        message=payload.message,
        idempotency_key=payload.idempotency_key,
    )
    return {
        "acknowledgement": "Enquiry received and queued for owner approval. This is not a confirmed order yet.",
        "is_confirmed": False,
        "order": serialize_order(db, order),
    }


@router.post("/enquiries/voice", response_model=VoiceOut)
async def submit_voice_enquiry(
    audio: UploadFile = File(...),
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    shop, customer = _get_customer_for_user(db, current_user)
    audio_bytes = await audio.read()
    transcript, _ = transcribe_audio_with_gemini(audio_bytes, audio.content_type or "audio/webm")
    order = create_enquiry_order(db=db, shop=shop, customer=customer, message=transcript)
    return VoiceOut(
        transcript=transcript,
        reply_text=(
            f"Enquiry {order.order_code} received and awaiting owner approval (not confirmed yet)."
        ),
        order_id=order.order_code,
    )


@router.post("/orders")
def submit_cart_order(
    payload: CartOrderIn,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    shop, customer = _get_customer_for_user(db, current_user)
    summary = ", ".join(f"{it.qty} {it.sku_code}" for it in payload.items)
    msg = f"Cart enquiry ({payload.delivery_requested}): {summary}"
    if payload.notes:
        msg += f" — {payload.notes}"
    order = create_enquiry_order(
        db=db,
        shop=shop,
        customer=customer,
        message=msg,
        idempotency_key=payload.idempotency_key,
        explicit_items=[(it.sku_code, it.qty) for it in payload.items],
        delivery_override=payload.delivery_requested,
    )
    return {
        "acknowledgement": "Order enquiry received and awaiting owner approval. This is not confirmed until approved.",
        "is_confirmed": False,
        "order": serialize_order(db, order),
    }


@router.get("/orders", response_model=list[OrderOut])
def customer_orders(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    _, customer = _get_customer_for_user(db, current_user)
    orders = (
        db.query(Order)
        .filter(Order.customer_id == customer.id)
        .order_by(Order.created_at.desc(), Order.id.asc())
        .all()
    )
    return [serialize_order(db, o) for o in orders]


@router.get("/orders/{order_code}", response_model=OrderOut)
def customer_order_detail(
    order_code: str,
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    _, customer = _get_customer_for_user(db, current_user)
    order = db.query(Order).filter(Order.order_code == order_code).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if order.customer_id != customer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: cannot view another customer's order",
        )
    return serialize_order(db, order)


@router.get("/khata", response_model=KhataDetailOut)
def customer_khata(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    shop, customer = _get_customer_for_user(db, current_user)
    return build_khata_detail(db, customer, shop)


@router.get("/payments")
def customer_payments(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    _, customer = _get_customer_for_user(db, current_user)
    payments = (
        db.query(Payment)
        .filter(Payment.customer_id == customer.id)
        .order_by(Payment.created_at.desc())
        .all()
    )
    return [
        {
            "id": p.id,
            "customer_code": customer.customer_code,
            "amount_paise": int(p.amount_paise),
            "amount_inr": paise_to_inr(int(p.amount_paise)),
            "method": p.method,
            "provider_ref": p.provider_ref,
            "notes": p.notes,
            "created_at": p.created_at.isoformat(),
        }
        for p in payments
    ]


@router.get("/quotations")
def customer_quotations(
    current_user: User = Depends(require_roles("customer")),
    db: Session = Depends(get_db),
):
    shop, customer = _get_customer_for_user(db, current_user)
    quotes = (
        db.query(Quotation)
        .filter(Quotation.customer_id == customer.id)
        .order_by(Quotation.created_at.desc())
        .all()
    )
    return [serialize_quotation(q, shop, customer, q.order) for q in quotes]
