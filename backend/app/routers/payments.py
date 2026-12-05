"""Khata Ledger, Payments, and Quotation PDF/JSON endpoints with strict RBAC & isolation."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..core.security import assert_customer_access, get_current_user, require_roles
from ..database import get_db
from ..models import Customer, Order, Payment, Quotation, Shop, User
from ..schemas.api import KhataDetailOut, RecordPaymentIn
from ..services.khata import build_khata_detail, record_payment_idempotent
from ..services.quotation import create_or_update_quotation, render_quotation_pdf, serialize_quotation
from ..utils.money import paise_to_inr

router = APIRouter(prefix="/api", tags=["Khata, Payments & Quotations"])


@router.post("/payments/record")
def record_payment(
    payload: RecordPaymentIn,
    current_user: User = Depends(require_roles("owner")),
    db: Session = Depends(get_db),
):
    shop = db.query(Shop).filter(Shop.id == current_user.shop_id).first()
    customer = None
    if payload.customer_code:
        customer = db.query(Customer).filter(Customer.customer_code == payload.customer_code).first()
    elif payload.customer_id is not None:
        customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    return record_payment_idempotent(
        db=db,
        shop=shop,
        customer=customer,
        payload=payload,
        actor_user_id=current_user.id,
    )


@router.get("/payments")
def list_payments(
    customer_code: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Payment).filter(Payment.shop_id == current_user.shop_id)
    if current_user.role == "customer":
        q = q.filter(Payment.customer_id == current_user.customer_id)
    elif customer_code:
        cust = db.query(Customer).filter(Customer.customer_code == customer_code).first()
        if not cust:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
        q = q.filter(Payment.customer_id == cust.id)

    payments = q.order_by(Payment.created_at.desc()).all()
    return [
        {
            "id": p.id,
            "customer_code": p.customer.customer_code,
            "customer_name": p.customer.name,
            "amount_paise": int(p.amount_paise),
            "amount_inr": paise_to_inr(int(p.amount_paise)),
            "method": p.method,
            "provider_ref": p.provider_ref,
            "notes": p.notes,
            "created_at": p.created_at.isoformat(),
        }
        for p in payments
    ]


@router.get("/ledger/{customer_ref}", response_model=KhataDetailOut)
def get_customer_ledger(
    customer_ref: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if customer_ref.isdigit():
        customer = db.query(Customer).filter(Customer.id == int(customer_ref)).first()
    else:
        customer = db.query(Customer).filter(Customer.customer_code == customer_ref).first()
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")

    assert_customer_access(current_user, customer.id)
    shop = db.query(Shop).filter(Shop.id == customer.shop_id).first()
    return build_khata_detail(db, customer, shop)


def _resolve_quotation(db: Session, code_or_order: str) -> tuple[Quotation, Shop, Customer, Order]:
    quote = (
        db.query(Quotation)
        .filter(or_(Quotation.quotation_code == code_or_order))
        .first()
    )
    if not quote:
        order = db.query(Order).filter(Order.order_code == code_or_order).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation or order not found")
        quote = create_or_update_quotation(db, order, status="issued" if order.is_executed else "draft")
        db.commit()
    else:
        order = quote.order
    shop = db.query(Shop).filter(Shop.id == quote.shop_id).first()
    customer = db.query(Customer).filter(Customer.id == quote.customer_id).first()
    return quote, shop, customer, order


@router.get("/quotations/{code_or_order}")
def get_quotation_json(
    code_or_order: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quote, shop, customer, order = _resolve_quotation(db, code_or_order)
    assert_customer_access(current_user, customer.id)
    return serialize_quotation(quote, shop, customer, order)


@router.get("/quotations/{code_or_order}/pdf")
def get_quotation_pdf(
    code_or_order: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quote, shop, customer, order = _resolve_quotation(db, code_or_order)
    assert_customer_access(current_user, customer.id)
    pdf_bytes = render_quotation_pdf(quote, shop, customer, order)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{quote.quotation_code}.pdf"',
        },
    )
