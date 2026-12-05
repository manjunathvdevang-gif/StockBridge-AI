"""Khata ledger, payment recording, overdue reports, and multilingual reminder drafts."""
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from ..models import Customer, LedgerEntry, Order, Payment, Shop
from ..schemas.api import CustomerOut, KhataDetailOut, LedgerEntryOut, RecordPaymentIn, ReminderDraftOut
from ..utils.money import format_inr
from .credit import evaluate_customer_credit, get_customer_outstanding_paise


def record_payment_idempotent(
    db: Session,
    shop: Shop,
    customer: Customer,
    payload: RecordPaymentIn,
    actor_user_id: int | None = None,
) -> dict:
    existing = db.query(Payment).filter(Payment.provider_ref == payload.provider_ref).first()
    if existing:
        return {
            "status": "duplicate_ignored",
            "payment_id": existing.id,
            "customer_code": customer.customer_code,
            "amount_paise": int(existing.amount_paise),
            "balance_paise": get_customer_outstanding_paise(db, customer.id),
        }

    order_id = None
    if payload.order_code:
        order = db.query(Order).filter(Order.order_code == payload.order_code).first()
        if not order or order.customer_id != customer.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found for customer")
        order_id = order.id

    payment = Payment(
        shop_id=shop.id,
        customer_id=customer.id,
        order_id=order_id,
        amount_paise=payload.amount_paise,
        method=payload.method,
        provider_ref=payload.provider_ref,
        notes=payload.notes,
        recorded_by_user_id=actor_user_id,
    )
    db.add(payment)
    db.flush()

    ledger_idem = f"ledger-credit-{payload.provider_ref}"
    db.add(
        LedgerEntry(
            shop_id=shop.id,
            customer_id=customer.id,
            order_id=order_id,
            payment_id=payment.id,
            entry_type="credit",
            amount_paise=payload.amount_paise,
            description=f"{payload.method.upper()} payment ({payload.provider_ref})",
            idempotency_key=ledger_idem,
            created_by_user_id=actor_user_id,
        )
    )
    db.commit()

    new_balance = get_customer_outstanding_paise(db, customer.id)
    if new_balance <= 0:
        customer.overdue_days = 0
        db.commit()

    return {
        "status": "recorded",
        "payment_id": payment.id,
        "customer_code": customer.customer_code,
        "credited_paise": payload.amount_paise,
        "balance_paise": new_balance,
    }


def build_customer_out(db: Session, customer: Customer, shop: Shop) -> CustomerOut:
    credit = evaluate_customer_credit(db, customer, shop)
    return CustomerOut(
        id=customer.id,
        customer_code=customer.customer_code,
        name=customer.name,
        phone=customer.phone,
        city=customer.city,
        tier=customer.tier,
        preferred_language=customer.preferred_language,
        credit_limit_paise=credit.credit_limit_paise,
        outstanding_paise=credit.outstanding_paise,
        available_headroom_paise=credit.available_headroom_paise,
        overdue_days=credit.overdue_days,
        avg_settlement_days=int(customer.avg_settlement_days),
        risk_flag=credit.risk_flag,
    )


def build_khata_detail(db: Session, customer: Customer, shop: Shop) -> KhataDetailOut:
    credit = evaluate_customer_credit(db, customer, shop)
    entries = (
        db.query(LedgerEntry)
        .filter(LedgerEntry.customer_id == customer.id)
        .order_by(LedgerEntry.id.desc())
        .all()
    )
    return KhataDetailOut(
        customer_code=customer.customer_code,
        customer_name=customer.name,
        outstanding_paise=credit.outstanding_paise,
        credit_limit_paise=credit.credit_limit_paise,
        available_headroom_paise=credit.available_headroom_paise,
        overdue_days=credit.overdue_days,
        credit_risk=credit.risk_flag,
        entries=[
            LedgerEntryOut(
                id=e.id,
                entry_type=e.entry_type,
                amount_paise=int(e.amount_paise),
                order_id=e.order_id,
                payment_id=e.payment_id,
                description=e.description,
                idempotency_key=e.idempotency_key,
                created_at=e.created_at,
            )
            for e in entries
        ],
    )


def generate_reminder_draft(db: Session, customer: Customer, shop: Shop, lang_override: str | None = None) -> ReminderDraftOut:
    outstanding = get_customer_outstanding_paise(db, customer.id)
    lang = (lang_override or customer.preferred_language or "en").lower()
    amt_str = format_inr(outstanding)

    if lang.startswith("kn"):
        msg = (
            f"ನಮಸ್ಕಾರ {customer.name} ಅವರಿಗೆ, {shop.name} ಕಡೆಯಿಂದ ವಿನಂತಿ: "
            f"ನಿಮ್ಮ ಖಾತಾ ಬಾಕಿ {amt_str} ({customer.overdue_days} ದಿನಗಳಿಂದ ಬಾಕಿ ಇದೆ). "
            f"ದಯವಿಟ್ಟು UPI ಮೂಲಕ ಪಾವತಿಸಿ ಸಹಕರಿಸಿ."
        )
    elif lang.startswith("hi"):
        msg = (
            f"नमस्ते {customer.name} जी, {shop.name} की ओर से विनम्र अनुरोध: "
            f"आपका बकाया खाता {amt_str} ({customer.overdue_days} दिनों से लंबित) है। "
            f"कृपया UPI द्वारा शीघ्र भुगतान करें।"
        )
    else:
        msg = (
            f"Hello {customer.name}, gentle reminder from {shop.name}: "
            f"your Khata balance of {amt_str} is pending ({customer.overdue_days} days overdue). "
            f"Please settle via UPI at your earliest convenience."
        )

    return ReminderDraftOut(
        customer_code=customer.customer_code,
        customer_name=customer.name,
        language=lang,
        outstanding_paise=outstanding,
        overdue_days=int(customer.overdue_days),
        draft_message=msg,
        sent=False,
    )
