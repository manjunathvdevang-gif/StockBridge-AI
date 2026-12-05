"""Compatibility endpoints matching frontend/src/api/client.ts without UI changes."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..ai.gemini_client import transcribe_audio_with_gemini
from ..core.security import get_compat_actor_or_401
from ..database import get_db
from ..models import Customer, Order, Product, Shop, User
from ..schemas.frontend_compat import (
    ApprovePayloadIn,
    OrderOut,
    ProductOut,
    ProductUpsertIn,
    VoiceOut,
)
from ..services.execution import (
    create_enquiry_order,
    execute_order_action,
    serialize_event,
    serialize_order,
    serialize_product,
)
from ..utils.events import sse_event_stream
from ..utils.money import inr_to_paise, pct_to_bps

router = APIRouter(tags=["Frontend Compatibility"])


@router.get("/orders", response_model=list[OrderOut])
def list_orders_compat(
    db: Session = Depends(get_db),
    actor: User | None = Depends(get_compat_actor_or_401),
):
    q = db.query(Order).order_by(Order.created_at.desc(), Order.id.asc())
    if actor and actor.role == "customer":
        q = q.filter(Order.customer_id == actor.customer_id)
    orders = q.all()
    return [serialize_order(db, o) for o in orders]


@router.get("/products", response_model=list[ProductOut])
def list_products_compat(
    db: Session = Depends(get_db),
    _actor: User | None = Depends(get_compat_actor_or_401),
):
    products = db.query(Product).order_by(Product.id.asc()).all()
    return [serialize_product(p) for p in products]


@router.post("/products", response_model=ProductOut)
def upsert_product_compat(
    payload: ProductUpsertIn,
    db: Session = Depends(get_db),
    actor: User | None = Depends(get_compat_actor_or_401),
):
    if actor and actor.role not in ("owner", "staff"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customers cannot modify product inventory",
        )
    if payload.stock_reserved > payload.stock_on_hand:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Reserved stock cannot exceed stock on hand",
        )

    shop = db.query(Shop).first()
    if not shop:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Shop not initialized")

    existing = None
    if payload.id:
        existing = db.query(Product).filter(Product.product_code == payload.id).first()
    if not existing:
        existing = db.query(Product).filter(Product.sku_code == payload.sku_code).first()

    if existing:
        existing.sku_code = payload.sku_code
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
        shop_id=shop.id,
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


@router.post("/orders/{order_id}/approve", response_model=OrderOut)
def approve_order_compat(
    order_id: str,
    payload: ApprovePayloadIn,
    db: Session = Depends(get_db),
    actor: User | None = Depends(get_compat_actor_or_401),
):
    if actor and actor.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only shop owners can approve, hold, or execute orders",
        )
    order = execute_order_action(
        db,
        order_code=order_id,
        payload=payload,
        actor_user_id=actor.id if actor else None,
    )
    return serialize_order(db, order)


@router.get("/orders/{order_id}/events")
async def stream_order_events_compat(
    order_id: str,
    once: bool = Query(default=False),
    db: Session = Depends(get_db),
    actor: User | None = Depends(get_compat_actor_or_401),
):
    order = db.query(Order).filter(Order.order_code == order_id).first()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    if actor and actor.role == "customer" and order.customer_id != actor.customer_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    initial = [serialize_event(ev, order.order_code).model_dump() for ev in order.events]
    if once:
        return initial

    return StreamingResponse(
        sse_event_stream(order.order_code, initial),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/voice", response_model=VoiceOut)
async def voice_order_compat(
    audio: UploadFile = File(...),
    customer_id: str = Form("KH-204"),
    db: Session = Depends(get_db),
    actor: User | None = Depends(get_compat_actor_or_401),
):
    audio_bytes = await audio.read()
    transcript, source = transcribe_audio_with_gemini(audio_bytes, audio.content_type or "audio/webm")

    shop = db.query(Shop).first()
    if actor and actor.role == "customer":
        customer = db.query(Customer).filter(Customer.id == actor.customer_id).first()
    else:
        customer = db.query(Customer).filter(Customer.customer_code == customer_id).first() or db.query(Customer).first()

    if not shop or not customer:
        return VoiceOut(
            transcript=transcript,
            reply_text=f"Transcribed ({source}). Ready for enquiry review.",
        )

    try:
        order = create_enquiry_order(db, shop, customer, transcript)
        return VoiceOut(
            transcript=transcript,
            reply_text=(
                f"Transcribed ({order.language.upper()}, {round(order.confidence_bps/100)}% conf). "
                f"Enquiry {order.order_code} created for {customer.name} — awaiting owner approval."
            ),
            order_id=order.order_code,
        )
    except HTTPException:
        return VoiceOut(
            transcript=transcript,
            reply_text="Voice note transcribed, but product quantities need clarification before creating an enquiry.",
        )
