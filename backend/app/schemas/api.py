from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class ExtractedItem(BaseModel):
    product_text: str = Field(min_length=1)
    qty: int = Field(gt=0, le=10000)


class AIOrderExtraction(BaseModel):
    items: list[ExtractedItem] = Field(default_factory=list)
    delivery: str = "tomorrow"
    language: str = "en"
    translated_text: str = ""
    confidence: float = Field(ge=0.0, le=1.0, default=0.85)
    extraction_status: Literal["ok", "ambiguous", "fallback"] = "ok"


class TextEnquiryIn(BaseModel):
    customer_code: str | None = None
    message: str = Field(min_length=2)
    idempotency_key: str | None = None


class CartItemIn(BaseModel):
    sku_code: str
    qty: int = Field(gt=0, le=10000)


class CartOrderIn(BaseModel):
    items: list[CartItemIn] = Field(min_length=1)
    delivery_requested: str = "Tomorrow"
    notes: str = ""
    idempotency_key: str | None = None


class ProductMatchCandidate(BaseModel):
    product_id: int
    sku_code: str
    name: str
    unit_price_paise: int
    available_stock: int
    score: float
    match_source: str


class AliasCreateIn(BaseModel):
    customer_code: str
    alias_text: str = Field(min_length=1)
    sku_code: str


class ItemResolveIn(BaseModel):
    sku_code: str
    save_alias: bool = True


class OwnerPolicyUpdateIn(BaseModel):
    overdue_threshold_days: int = Field(ge=1, le=365)
    auto_reject_overdue: bool = False


class RecordPaymentIn(BaseModel):
    customer_code: str | None = None
    customer_id: int | None = None
    amount_paise: int = Field(gt=0)
    method: Literal["upi", "cash", "bank_transfer", "cheque"] = "upi"
    provider_ref: str = Field(min_length=2)
    order_code: str | None = None
    notes: str | None = None


class SupplierRequestUpdateIn(BaseModel):
    status: Literal["pending", "ordered", "received", "cancelled"]


class CustomerOut(BaseModel):
    id: int
    customer_code: str
    name: str
    phone: str
    city: str
    tier: str
    preferred_language: str
    credit_limit_paise: int
    outstanding_paise: int
    available_headroom_paise: int
    overdue_days: int
    avg_settlement_days: int
    risk_flag: str


class LedgerEntryOut(BaseModel):
    id: int
    entry_type: str
    amount_paise: int
    order_id: int | None = None
    payment_id: int | None = None
    description: str
    idempotency_key: str
    created_at: datetime


class KhataDetailOut(BaseModel):
    customer_code: str
    customer_name: str
    outstanding_paise: int
    credit_limit_paise: int
    available_headroom_paise: int
    overdue_days: int
    credit_risk: str
    entries: list[LedgerEntryOut]


class ReminderDraftOut(BaseModel):
    customer_code: str
    customer_name: str
    language: str
    outstanding_paise: int
    overdue_days: int
    draft_message: str
    sent: bool = False
    note: str = "Draft generated only; not automatically transmitted."
