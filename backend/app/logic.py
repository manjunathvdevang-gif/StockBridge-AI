from sqlalchemy import func
from sqlalchemy.orm import Session
from .models import LedgerEntry, Product

def get_customer_balance_paise(db: Session, customer_id: int) -> int:
    debits = db.query(func.coalesce(func.sum(LedgerEntry.amount_paise), 0)).filter(
        LedgerEntry.customer_id == customer_id, LedgerEntry.entry_type == "debit"
    ).scalar()
    credits = db.query(func.coalesce(func.sum(LedgerEntry.amount_paise), 0)).filter(
        LedgerEntry.customer_id == customer_id, LedgerEntry.entry_type == "credit"
    ).scalar()
    return int(debits - credits)

def evaluate_credit(balance_paise: int, limit_paise: int, overdue_days: int, order_paise: int) -> str:
    if overdue_days > 45:
        return "HOLD"
    if (balance_paise + order_paise) > limit_paise:
        return "PARTIAL"
    return "OK"