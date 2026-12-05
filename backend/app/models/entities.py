from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from ..database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Shop(Base):
    __tablename__ = "shops"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    gstin = Column(String(32), nullable=False, default="29AABCS1429B1ZB")
    city = Column(String(100), nullable=False, default="Bengaluru")
    phone = Column(String(32), nullable=False, default="+919800000000")
    overdue_threshold_days = Column(Integer, nullable=False, default=45)
    auto_reject_overdue = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    users = relationship("User", back_populates="shop")
    customers = relationship("Customer", back_populates="shop")
    products = relationship("Product", back_populates="shop")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(200), nullable=False)
    role = Column(String(32), nullable=False, index=True)  # owner | staff | customer
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    shop = relationship("Shop", back_populates="users")
    customer = relationship("Customer", back_populates="users")

    __table_args__ = (
        CheckConstraint("role IN ('owner', 'staff', 'customer')", name="ck_user_role"),
    )


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_code = Column(String(32), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    phone = Column(String(32), unique=True, nullable=False)
    city = Column(String(100), nullable=False, default="Bengaluru")
    tier = Column(String(64), nullable=False, default="Standard")
    preferred_language = Column(String(16), nullable=False, default="kn")
    credit_limit_paise = Column(BigInteger, nullable=False, default=10000000)
    overdue_days = Column(Integer, nullable=False, default=0)
    avg_settlement_days = Column(Integer, nullable=False, default=15)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    shop = relationship("Shop", back_populates="customers")
    users = relationship("User", back_populates="customer")
    orders = relationship("Order", back_populates="customer")
    aliases = relationship("CustomerAlias", back_populates="customer")
    ledger_entries = relationship("LedgerEntry", back_populates="customer")
    payments = relationship("Payment", back_populates="customer")

    __table_args__ = (
        CheckConstraint("credit_limit_paise >= 0", name="ck_customer_credit_limit_nonneg"),
        CheckConstraint("overdue_days >= 0", name="ck_customer_overdue_nonneg"),
    )


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    product_code = Column(String(32), unique=True, nullable=False, index=True)
    sku_code = Column(String(64), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=False)
    category = Column(String(100), nullable=False, index=True)
    aliases_json = Column(JSON, nullable=False, default=list)
    unit_price_paise = Column(BigInteger, nullable=False)
    gst_rate_bps = Column(Integer, nullable=False, default=1800)
    stock_on_hand = Column(Integer, nullable=False, default=0)
    stock_reserved = Column(Integer, nullable=False, default=0)
    reorder_level = Column(Integer, nullable=False, default=10)
    margin_bps = Column(Integer, nullable=False, default=1800)
    substitute_sku_code = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    shop = relationship("Shop", back_populates="products")

    __table_args__ = (
        CheckConstraint("unit_price_paise > 0", name="ck_product_price_pos"),
        CheckConstraint("stock_on_hand >= 0", name="ck_product_stock_nonneg"),
        CheckConstraint("stock_reserved >= 0", name="ck_product_reserved_nonneg"),
        CheckConstraint("stock_reserved <= stock_on_hand", name="ck_product_no_oversell"),
    )


class CustomerAlias(Base):
    __tablename__ = "customer_aliases"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    alias_text = Column(String(200), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    usage_count = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    customer = relationship("Customer", back_populates="aliases")
    product = relationship("Product")

    __table_args__ = (
        UniqueConstraint("customer_id", "alias_text", name="uq_customer_alias"),
    )


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    order_code = Column(String(32), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    execution_idempotency_key = Column(String(128), unique=True, nullable=True)
    raw_message = Column(Text, nullable=False)
    translated_message = Column(Text, nullable=False, default="")
    language = Column(String(16), nullable=False, default="en")
    confidence_bps = Column(Integer, nullable=False, default=9000)
    delivery_requested = Column(String(128), nullable=False, default="Standard Delivery")
    delivery_window = Column(String(128), nullable=False, default="Tomorrow 9:00 AM")
    status = Column(String(32), nullable=False, default="awaiting_approval", index=True)
    selected_plan_id = Column(String(32), nullable=False, default="PLN-A")
    discount_bps = Column(Integer, nullable=False, default=0)
    subtotal_paise = Column(BigInteger, nullable=False, default=0)
    discount_paise = Column(BigInteger, nullable=False, default=0)
    taxable_paise = Column(BigInteger, nullable=False, default=0)
    gst_paise = Column(BigInteger, nullable=False, default=0)
    total_paise = Column(BigInteger, nullable=False, default=0)
    plans_json = Column(JSON, nullable=False, default=list)
    approved_quantities_json = Column(JSON, nullable=False, default=dict)
    credit_flag = Column(String(16), nullable=False, default="ok")
    credit_reason = Column(Text, nullable=False, default="")
    is_executed = Column(Boolean, nullable=False, default=False)
    executed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id")
    events = relationship("ExecutionEvent", back_populates="order", cascade="all, delete-orphan", order_by="ExecutionEvent.id")
    quotation = relationship("Quotation", back_populates="order", uselist=False)


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    item_code = Column(String(32), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    sku_code = Column(String(64), nullable=False)
    sku_text = Column(String(255), nullable=False)
    matched_name = Column(String(255), nullable=False)
    alias_used = Column(String(255), nullable=False, default="Exact match")
    qty_requested = Column(Integer, nullable=False)
    qty_approved = Column(Integer, nullable=False, default=0)
    qty_reserved = Column(Integer, nullable=False, default=0)
    unit_price_paise = Column(BigInteger, nullable=False, default=0)
    gst_rate_bps = Column(Integer, nullable=False, default=1800)
    confidence_bps = Column(Integer, nullable=False, default=9000)
    ambiguous = Column(Boolean, nullable=False, default=False)
    candidates_json = Column(JSON, nullable=False, default=list)
    note = Column(Text, nullable=True)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")

    __table_args__ = (
        CheckConstraint("qty_requested > 0", name="ck_order_item_qty_pos"),
        CheckConstraint("qty_approved >= 0", name="ck_order_item_approved_nonneg"),
        CheckConstraint("qty_reserved >= 0", name="ck_order_item_reserved_nonneg"),
    )


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    amount_paise = Column(BigInteger, nullable=False)
    method = Column(String(32), nullable=False, default="upi")  # upi | cash | bank_transfer | cheque
    provider_ref = Column(String(128), unique=True, nullable=False, index=True)
    notes = Column(String(255), nullable=True)
    recorded_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    customer = relationship("Customer", back_populates="payments")

    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_payment_amount_pos"),
    )


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id", ondelete="SET NULL"), nullable=True, index=True)
    entry_type = Column(String(16), nullable=False)  # debit | credit
    amount_paise = Column(BigInteger, nullable=False)
    description = Column(String(255), nullable=False, default="")
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    customer = relationship("Customer", back_populates="ledger_entries")

    __table_args__ = (
        CheckConstraint("entry_type IN ('debit', 'credit')", name="ck_ledger_entry_type"),
        CheckConstraint("amount_paise > 0", name="ck_ledger_amount_pos"),
        Index("ix_ledger_customer_created", "customer_id", "created_at"),
    )


class Quotation(Base):
    __tablename__ = "quotations"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    quotation_code = Column(String(32), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True)
    subtotal_paise = Column(BigInteger, nullable=False)
    discount_paise = Column(BigInteger, nullable=False, default=0)
    taxable_paise = Column(BigInteger, nullable=False)
    gst_paise = Column(BigInteger, nullable=False)
    total_paise = Column(BigInteger, nullable=False)
    delivery_window = Column(String(128), nullable=False)
    status = Column(String(32), nullable=False, default="issued")  # draft | issued | accepted | cancelled
    line_items_json = Column(JSON, nullable=False, default=list)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    order = relationship("Order", back_populates="quotation")


class SupplierRequest(Base):
    __tablename__ = "supplier_requests"

    id = Column(Integer, primary_key=True, index=True)
    shop_id = Column(Integer, ForeignKey("shops.id", ondelete="CASCADE"), nullable=False, index=True)
    request_code = Column(String(32), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False, index=True)
    sku_code = Column(String(64), nullable=False)
    product_name = Column(String(255), nullable=False)
    qty_requested = Column(Integer, nullable=False)
    status = Column(String(32), nullable=False, default="pending")  # pending | ordered | received | cancelled
    supplier_name = Column(String(200), nullable=False, default="Authorized Brand Distributor")
    eta_days = Column(Integer, nullable=False, default=1)
    idempotency_key = Column(String(128), unique=True, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)

    __table_args__ = (
        CheckConstraint("qty_requested > 0", name="ck_supplier_req_qty_pos"),
    )


class ExecutionEvent(Base):
    __tablename__ = "execution_events"

    id = Column(Integer, primary_key=True, index=True)
    event_key = Column(String(64), unique=True, nullable=False, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    step = Column(String(64), nullable=False)
    detail = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="done")  # attempted | done | failed
    idempotency_key = Column(String(128), nullable=False, index=True)
    retryable = Column(Boolean, nullable=False, default=False)
    ts_display = Column(String(16), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    order = relationship("Order", back_populates="events")
