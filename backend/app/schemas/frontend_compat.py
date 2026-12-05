"""Exact Pydantic schemas matching frontend/src/types/index.ts."""
from typing import Literal
from pydantic import BaseModel, Field


OrderStatus = Literal[
    "awaiting_approval",
    "approved",
    "partial_dispatch",
    "on_hold",
    "failed_recovery",
]


class ParsedItemOut(BaseModel):
    id: str
    sku_code: str
    sku_text: str
    matched_name: str
    alias_used: str
    qty_requested: int
    qty_available: int
    qty_reserved: int
    unit_price: float
    gst_rate: float
    confidence: float
    ambiguous: bool = False
    note: str | None = None


class PlanStepOut(BaseModel):
    label: str
    detail: str


class PlanOut(BaseModel):
    id: str
    code: Literal["A", "B", "C"]
    title: str
    summary: str
    steps: list[PlanStepOut]
    margin_pct: float
    delay_days: int
    credit_risk: Literal["low", "medium", "high"]
    score: int
    proposed_quantities: dict[str, int]
    suggested_discount_pct: float


class KhataSnapshotOut(BaseModel):
    customer_id: str
    customer_name: str
    city: str
    tier: str
    outstanding_inr: float
    credit_limit_inr: float
    overdue_days: int
    avg_settlement_days: int
    risk_flag: Literal["ok", "warning", "risk"]


class FactsOut(BaseModel):
    ship_now_units: int
    pending_units: int
    subtotal_inr: float
    gst_inr: float
    total_inr: float
    delivery_window: str
    credit_flag: Literal["ok", "warning", "risk"]
    credit_reason: str
    plans: list[PlanOut]


class AuditEventOut(BaseModel):
    key: str
    order_id: str
    step: str
    detail: str
    status: Literal["attempted", "done", "failed"]
    ts: str
    idempotency_key: str
    retryable: bool = False


class OrderOut(BaseModel):
    id: str
    customer_id: str
    customer_name: str
    raw_message: str
    translated_message: str
    lang: str
    confidence: float
    delivery_requested: str
    status: OrderStatus
    created_at: str
    items: list[ParsedItemOut]
    khata: KhataSnapshotOut
    facts: FactsOut
    selected_plan_id: str
    discount_pct: float
    approved_quantities: dict[str, int]
    events: list[AuditEventOut]


class ProductOut(BaseModel):
    id: str
    sku_code: str
    name: str
    category: str
    aliases: list[str]
    unit_price: float
    gst_rate: float
    stock_on_hand: int
    stock_reserved: int
    reorder_level: int
    margin_pct: float


class ProductUpsertIn(BaseModel):
    id: str | None = None
    sku_code: str = Field(min_length=2)
    name: str = Field(min_length=2)
    category: str = Field(min_length=2)
    aliases: list[str] = Field(default_factory=list)
    unit_price: float = Field(gt=0)
    gst_rate: float = Field(ge=0, le=28, default=18)
    stock_on_hand: int = Field(ge=0)
    stock_reserved: int = Field(ge=0, default=0)
    reorder_level: int = Field(ge=0, default=10)
    margin_pct: float = Field(ge=0, le=100, default=18)


class ApprovePayloadIn(BaseModel):
    orderId: str | None = None
    planId: str | None = None
    discount: float | None = Field(default=None, ge=0, le=25)
    quantities: dict[str, int] | None = None
    action: Literal["approve", "reject", "simulate_crash", "retry"] = "approve"


class VoiceOut(BaseModel):
    transcript: str
    reply_text: str
    reply_audio_url: str | None = None
    order_id: str | None = None
