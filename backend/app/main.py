import os
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import Base, engine, get_db
from .models import Product, Customer, Order, LedgerEntry
from .logic import get_customer_balance_paise, evaluate_credit

Base.metadata.create_all(bind=engine)

app = FastAPI(title="StockBridge AI Backend")

allowed_origins = os.getenv("CORS_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz")
def healthz(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.post("/api/seed")
def seed_data(db: Session = Depends(get_db)):
    sample_products = [
        Product(sku="SKU-CF-1200", name="Crompton 1200mm Ceiling Fan White", price_paise=185000, stock_qty=8),
        Product(sku="SKU-LED-009", name="9W B22 LED Bulb Cool White", price_paise=9500, stock_qty=120),
        Product(sku="SKU-WR-15", name="1.5 sq mm FR PVC Copper Wire 90m", price_paise=145000, stock_qty=25),
    ]
    for p in sample_products:
        if not db.query(Product).filter(Product.sku == p.sku).first():
            db.add(p)

    sample_customers = [
        Customer(
            id=1,
            name="Ramesh Electricals",
            phone="+919800000001",
            credit_limit_paise=10000000,  # ₹1,00,000
            overdue_days=12,
            language="kn",
        ),
        Customer(
            id=2,
            name="Suresh Hardware & Traders",
            phone="+919800000002",
            credit_limit_paise=5000000,   # ₹50,000
            overdue_days=52,              # > 45 days -> HOLD
            language="hi",
        ),
    ]
    for c in sample_customers:
        if not db.query(Customer).filter(Customer.id == c.id).first():
            db.add(c)

    db.commit()
    return {"status": "seeded", "products": len(sample_products), "customers": len(sample_customers)}


class OrderItemIn(BaseModel):
    sku: str
    qty: int


class OrderCheckIn(BaseModel):
    customer_id: int
    items: list[OrderItemIn]


class CreateOrderIn(BaseModel):
    idempotency_key: str
    customer_id: int
    items: list[OrderItemIn]


@app.post("/api/orders/evaluate")
def evaluate_order(payload: OrderCheckIn, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    line_items = []
    total_paise = 0
    for item in payload.items:
        prod = db.query(Product).filter(Product.sku == item.sku).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Unknown SKU: {item.sku}")
        ship_qty = min(prod.stock_qty, item.qty)
        line_total = ship_qty * prod.price_paise
        total_paise += line_total
        line_items.append({
            "sku": prod.sku,
            "name": prod.name,
            "requested": item.qty,
            "available_to_ship": ship_qty,
            "short": max(0, item.qty - ship_qty),
            "subtotal_paise": line_total,
        })

    balance = get_customer_balance_paise(db, customer.id)
    credit_decision = evaluate_credit(balance, customer.credit_limit_paise, customer.overdue_days, total_paise)

    return {
        "customer_id": customer.id,
        "credit_decision": credit_decision,
        "current_balance_paise": balance,
        "order_total_paise": total_paise,
        "items": line_items,
    }


@app.post("/api/orders")
def create_order(payload: CreateOrderIn, db: Session = Depends(get_db)):
    existing = db.query(Order).filter(Order.idempotency_key == payload.idempotency_key).first()
    if existing:
        return {"order_id": existing.id, "status": existing.status, "total_paise": existing.total_paise, "duplicate": True}

    eval_res = evaluate_order(OrderCheckIn(customer_id=payload.customer_id, items=payload.items), db)
    order = Order(
        idempotency_key=payload.idempotency_key,
        customer_id=payload.customer_id,
        total_paise=eval_res["order_total_paise"],
        status="PENDING_APPROVAL",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return {"order_id": order.id, "status": order.status, "total_paise": order.total_paise, "evaluation": eval_res}


@app.post("/api/orders/{order_id}/approve")
def approve_order(order_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status == "APPROVED":
        return {"order_id": order.id, "status": order.status, "already_approved": True}

    order.status = "APPROVED"
    db.add(
        LedgerEntry(
            customer_id=order.customer_id,
            entry_type="debit",
            amount_paise=order.total_paise,
            order_id=order.id,
            provider_ref=f"order-{order.id}",
        )
    )
    db.commit()
    return {"order_id": order.id, "status": order.status, "debited_paise": order.total_paise}


@app.get("/api/ledger/{customer_id}")
def get_ledger(customer_id: int, db: Session = Depends(get_db)):
    customer = db.query(Customer).filter(Customer.id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")

    entries = db.query(LedgerEntry).filter(LedgerEntry.customer_id == customer_id).order_by(LedgerEntry.id.desc()).all()
    balance = get_customer_balance_paise(db, customer_id)

    return {
        "customer_id": customer.id,
        "name": customer.name,
        "balance_paise": balance,
        "credit_limit_paise": customer.credit_limit_paise,
        "overdue_days": customer.overdue_days,
        "entries": [
            {
                "id": e.id,
                "type": e.entry_type,
                "amount_paise": e.amount_paise,
                "order_id": e.order_id,
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }