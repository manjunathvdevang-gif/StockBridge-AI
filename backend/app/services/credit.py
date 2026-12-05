"""Deterministic integer-paise credit & Khata risk engine."""
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Customer, LedgerEntry, Shop
from ..utils.money import format_inr


@dataclass
class CreditEvaluation:
    outstanding_paise: int
    credit_limit_paise: int
    available_headroom_paise: int
    overdue_days: int
    risk_flag: Literal["ok", "warning", "risk"]
    reason: str
    policy_note: str


def get_customer_outstanding_paise(db: Session, customer_id: int) -> int:
    debits = (
        db.query(func.coalesce(func.sum(LedgerEntry.amount_paise), 0))
        .filter(LedgerEntry.customer_id == customer_id, LedgerEntry.entry_type == "debit")
        .scalar()
    )
    credits = (
        db.query(func.coalesce(func.sum(LedgerEntry.amount_paise), 0))
        .filter(LedgerEntry.customer_id == customer_id, LedgerEntry.entry_type == "credit")
        .scalar()
    )
    return int(debits or 0) - int(credits or 0)


def evaluate_customer_credit(
    db: Session,
    customer: Customer,
    shop: Shop,
    pending_order_paise: int = 0,
) -> CreditEvaluation:
    outstanding = get_customer_outstanding_paise(db, customer.id)
    limit = int(customer.credit_limit_paise)
    headroom = max(0, limit - outstanding)
    overdue = int(customer.overdue_days)
    threshold = int(shop.overdue_threshold_days)

    projected = outstanding + max(0, pending_order_paise)
    util_pct = (outstanding * 100 // limit) if limit > 0 else 100

    if overdue > threshold or (limit > 0 and projected > limit and outstanding > 0):
        risk_flag: Literal["ok", "warning", "risk"] = "risk"
        if overdue > threshold:
            reason = f"{format_inr(outstanding)} outstanding for {overdue} days against {format_inr(limit)} Khata limit"
        else:
            reason = f"Projected balance {format_inr(projected)} exceeds {format_inr(limit)} Khata limit"
        policy_note = (
            "Owner policy flags overdue/over-limit accounts for review (not auto-rejected)."
            if not shop.auto_reject_overdue
            else "Strict overdue policy active."
        )
    elif overdue > max(15, threshold - 15) or util_pct >= 75:
        risk_flag = "warning"
        reason = f"{util_pct}% Khata limit utilized ({format_inr(outstanding)} / {format_inr(limit)}), {overdue}d overdue"
        policy_note = "Monitor collection or request partial UPI payment."
    else:
        risk_flag = "ok"
        reason = f"Only {util_pct}% credit limit utilized; {customer.avg_settlement_days}-day average settlement"
        policy_note = "Healthy Khata standing."

    return CreditEvaluation(
        outstanding_paise=outstanding,
        credit_limit_paise=limit,
        available_headroom_paise=headroom,
        overdue_days=overdue,
        risk_flag=risk_flag,
        reason=reason,
        policy_note=policy_note,
    )
