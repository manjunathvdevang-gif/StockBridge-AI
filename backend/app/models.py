from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, UniqueConstraint
from .db import Base

class Product(Base):
    __tablename__ = "products"
    sku = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    price_paise = Column(Integer, nullable=False)   # ₹450.00 -> 45000
    stock_qty = Column(Integer, nullable=False, default=0)

class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    phone = Column(String, unique=True, nullable=False)
    credit_limit_paise = Column(Integer, nullable=False, default=10000000)  # ₹1,00,000
    overdue_days = Column(Integer, nullable=False, default=0)
    language = Column(String, nullable=False, default="kn")

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True, index=True)
    idempotency_key = Column(String, unique=True, nullable=False)  # Prevents duplicate orders
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    total_paise = Column(Integer, nullable=False)
    status = Column(String, nullable=False, default="PENDING_APPROVAL")
    created_at = Column(DateTime, default=datetime.utcnow)

class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    entry_type = Column(String, nullable=False)     # "debit" (order) or "credit" (payment)
    amount_paise = Column(Integer, nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    provider_ref = Column(String, unique=True, nullable=True)  # Prevents duplicate webhooks
    created_at = Column(DateTime, default=datetime.utcnow)

    class OrderItem(Base):
    __tablename__ = "order_items"
    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    sku = Column(String, ForeignKey("products.sku"), nullable=False)
    requested_qty = Column(Integer, nullable=False)
    ship_qty = Column(Integer, nullable=False)
    unit_price_paise = Column(Integer, nullable=False)