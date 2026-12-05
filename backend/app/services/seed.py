"""Idempotent demo database seeder matching prompt specs and frontend mockData."""
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..core.security import hash_password
from ..models import (
    Customer,
    CustomerAlias,
    ExecutionEvent,
    LedgerEntry,
    Order,
    OrderItem,
    Product,
    Shop,
    User,
)
from ..utils.money import inr_to_paise
from .quotation import create_or_update_quotation


def ensure_seed_data(db: Session) -> None:
    shop = db.query(Shop).filter(Shop.code == "SHOP-BLR-01").first()
    if not shop:
        shop = Shop(
            code="SHOP-BLR-01",
            name="StockBridge Wholesale Electricals",
            gstin="29AABCS1429B1ZB",
            city="Bengaluru",
            phone="+919800000000",
            overdue_threshold_days=45,
            auto_reject_overdue=False,
        )
        db.add(shop)
        db.flush()

    if db.query(Customer).count() > 0:
        return

    # Customers (exact demo figures from prompt + frontend)
    ravi = Customer(
        shop_id=shop.id,
        customer_code="KH-204",
        name="Ravi Electricals",
        phone="+919845000204",
        city="Bengaluru",
        tier="Repeat Buyer",
        preferred_language="kn",
        credit_limit_paise=inr_to_paise(100000),  # ₹1,00,000
        overdue_days=47,
        avg_settlement_days=34,
    )
    ganesh = Customer(
        shop_id=shop.id,
        customer_code="KH-118",
        name="Shree Ganesh Hardware",
        phone="+919829000118",
        city="Jaipur",
        tier="Gold Ledger",
        preferred_language="hi",
        credit_limit_paise=inr_to_paise(150000),  # ₹1,50,000
        overdue_days=12,
        avg_settlement_days=14,
    )
    kaveri = Customer(
        shop_id=shop.id,
        customer_code="KH-309",
        name="Kaveri Traders",
        phone="+919844000309",
        city="Mysuru",
        tier="Credit Watch",
        preferred_language="kn",
        credit_limit_paise=inr_to_paise(100000),  # ₹1,00,000
        overdue_days=63,
        avg_settlement_days=58,
    )
    db.add_all([ravi, ganesh, kaveri])
    db.flush()

    # Demo Users (all password: demo123)
    demo_pw = hash_password("demo123")
    users = [
        User(
            shop_id=shop.id,
            email="owner@demo.com",
            password_hash=demo_pw,
            full_name="Manjunath (Owner)",
            role="owner",
        ),
        User(
            shop_id=shop.id,
            email="staff@demo.com",
            password_hash=demo_pw,
            full_name="Karthik (Staff)",
            role="staff",
        ),
        User(
            shop_id=shop.id,
            email="ravi@demo.com",
            password_hash=demo_pw,
            full_name="Ravi Kumar",
            role="customer",
            customer_id=ravi.id,
        ),
        User(
            shop_id=shop.id,
            email="hindi@demo.com",
            password_hash=demo_pw,
            full_name="Ganesh Sharma",
            role="customer",
            customer_id=ganesh.id,
        ),
    ]
    db.add_all(users)
    db.flush()

    # Opening Khata balances in integer paise
    db.add_all([
        LedgerEntry(
            shop_id=shop.id,
            customer_id=ravi.id,
            entry_type="debit",
            amount_paise=inr_to_paise(84000),  # ₹84,000 outstanding
            description="Opening Khata balance (47 days overdue)",
            idempotency_key="seed-opening-KH-204",
        ),
        LedgerEntry(
            shop_id=shop.id,
            customer_id=ganesh.id,
            entry_type="debit",
            amount_paise=inr_to_paise(22000),  # ₹22,000 outstanding
            description="Opening Khata balance",
            idempotency_key="seed-opening-KH-118",
        ),
        LedgerEntry(
            shop_id=shop.id,
            customer_id=kaveri.id,
            entry_type="debit",
            amount_paise=inr_to_paise(96500),  # ₹96,500 outstanding
            description="Opening Khata balance (63 days overdue)",
            idempotency_key="seed-opening-KH-309",
        ),
    ])

    # Products: Ceiling fan available = 12 - 4 = 8; LED bulb available = 34 - 4 = 30
    p1 = Product(
        shop_id=shop.id,
        product_code="PRD-101",
        sku_code="FAN-CROM-48",
        name='Crompton High-Speed Ceiling Fan 48"',
        category="Fans",
        aliases_json=["fans", "fan", "ceiling fan", "pankha", "crompton fan"],
        unit_price_paise=inr_to_paise(1650),
        gst_rate_bps=1800,
        stock_on_hand=12,
        stock_reserved=4,
        reorder_level=15,
        margin_bps=1840,
        substitute_sku_code="FAN-HAV-48",
    )
    p2 = Product(
        shop_id=shop.id,
        product_code="PRD-102",
        sku_code="LED-PHIL-9W",
        name="Philips 9W B22 LED Bulb (Pack)",
        category="Lighting",
        aliases_json=["LED bulbs", "led bulb", "9w bulb", "patti", "bulb", "bulbs"],
        unit_price_paise=inr_to_paise(110),
        gst_rate_bps=1800,
        stock_on_hand=34,
        stock_reserved=4,
        reorder_level=20,
        margin_bps=2200,
    )
    p3 = Product(
        shop_id=shop.id,
        product_code="PRD-103",
        sku_code="FAN-HAV-48",
        name='Havells Ambrose Ceiling Fan 48"',
        category="Fans",
        aliases_json=["havells fan", "alt fan", "equivalent fan"],
        unit_price_paise=inr_to_paise(1690),
        gst_rate_bps=1800,
        stock_on_hand=22,
        stock_reserved=2,
        reorder_level=10,
        margin_bps=1650,
    )
    p4 = Product(
        shop_id=shop.id,
        product_code="PRD-104",
        sku_code="SW-ANCH-6A",
        name="Anchor Roma 6A Modular Switch",
        category="Switchgear",
        aliases_json=["modular switches", "switches", "6a switch", "roma"],
        unit_price_paise=inr_to_paise(85),
        gst_rate_bps=1800,
        stock_on_hand=110,
        stock_reserved=15,
        reorder_level=40,
        margin_bps=2450,
    )
    p5 = Product(
        shop_id=shop.id,
        product_code="PRD-105",
        sku_code="STB-VG-4K",
        name="V-Guard 4kVA Digital Stabilizer",
        category="Power Backup",
        aliases_json=["stabilizers", "stabilizer", "voltage stabilizers", "vguard 4kva"],
        unit_price_paise=inr_to_paise(2450),
        gst_rate_bps=1800,
        stock_on_hand=30,
        stock_reserved=2,
        reorder_level=8,
        margin_bps=1920,
    )
    p6 = Product(
        shop_id=shop.id,
        product_code="PRD-106",
        sku_code="CAB-POL-15",
        name="Polycab 1.5sqmm FR Wire (90m)",
        category="Cables",
        aliases_json=["1.5 wire", "polycab wire", "copper wire", "wire coil"],
        unit_price_paise=inr_to_paise(1450),
        gst_rate_bps=1800,
        stock_on_hand=40,
        stock_reserved=5,
        reorder_level=12,
        margin_bps=2050,
    )
    p7 = Product(
        shop_id=shop.id,
        product_code="PRD-107",
        sku_code="MCB-SCH-32",
        name="Schneider 32A DP MCB",
        category="Switchgear",
        aliases_json=["mcb", "32a mcb", "breaker"],
        unit_price_paise=inr_to_paise(320),
        gst_rate_bps=1800,
        stock_on_hand=55,
        stock_reserved=5,
        reorder_level=15,
        margin_bps=2300,
    )
    db.add_all([p1, p2, p3, p4, p5, p6, p7])
    db.flush()

    # Customer-specific aliases
    db.add_all([
        CustomerAlias(shop_id=shop.id, customer_id=ravi.id, alias_text="fans", product_id=p1.id, usage_count=9),
        CustomerAlias(shop_id=shop.id, customer_id=ravi.id, alias_text="fan", product_id=p1.id, usage_count=6),
        CustomerAlias(shop_id=shop.id, customer_id=ravi.id, alias_text="led bulbs", product_id=p2.id, usage_count=7),
        CustomerAlias(shop_id=shop.id, customer_id=ravi.id, alias_text="led bulb", product_id=p2.id, usage_count=5),
        CustomerAlias(shop_id=shop.id, customer_id=ganesh.id, alias_text="ceiling fans", product_id=p1.id, usage_count=4),
        CustomerAlias(shop_id=shop.id, customer_id=ganesh.id, alias_text="modular switches", product_id=p4.id, usage_count=5),
    ])

    # Seed Orders matching frontend mockData
    o1 = Order(
        shop_id=shop.id,
        order_code="ORD-8941",
        customer_id=ravi.id,
        idempotency_key="seed-ORD-8941",
        raw_message="Anna, 15 fans mattu 20 LED bulbs, naale bekku.",
        translated_message="Brother, I need 15 fans and 20 LED bulbs tomorrow.",
        language="kn-en",
        confidence_bps=9600,
        delivery_requested="Tomorrow (10:00 AM)",
        delivery_window="Tomorrow 9:00 AM",
        status="awaiting_approval",
        selected_plan_id="PLN-A",
        discount_bps=200,
        subtotal_paise=1540000,
        discount_paise=30800,
        taxable_paise=1509200,
        gst_paise=271656,
        total_paise=1780856,
        plans_json=[
            {
                "id": "PLN-A",
                "code": "A",
                "plan_type": "partial",
                "title": "Partial Fulfilment Today + ₹10k Khata Collection",
                "summary": "Dispatch 8 available Fans + 20 LED Bulbs tomorrow morning; collect ₹10,000 partial due via UPI on delivery.",
                "steps": [
                    {"label": "Reserve Stock", "detail": "Lock 8 FAN-CROM-48 + 20 LED-PHIL-9W"},
                    {"label": "Credit Guard", "detail": "Request ₹10,000 UPI clearance on delivery"},
                ],
                "margin_pct": 18.4,
                "delay_days": 0,
                "credit_risk": "medium",
                "score": 92,
                "proposed_quantities": {"ITM-1": 8, "ITM-2": 20},
                "suggested_discount_pct": 2,
            },
            {
                "id": "PLN-B",
                "code": "B",
                "plan_type": "restock",
                "title": "Split Dispatch + 24h Supplier Restock",
                "summary": "Ship 8 Fans + 20 Bulbs tomorrow and trigger urgent supplier PO for remaining 7 Fans (+1 day).",
                "steps": [
                    {"label": "Partial Dispatch", "detail": "Ship 8 Fans + 20 LED Bulbs tomorrow"},
                    {"label": "Restock PO", "detail": "Auto-raise PO for 7 FAN-CROM-48"},
                ],
                "margin_pct": 17.1,
                "delay_days": 1,
                "credit_risk": "medium",
                "score": 85,
                "proposed_quantities": {"ITM-1": 15, "ITM-2": 20},
                "suggested_discount_pct": 0,
            },
            {
                "id": "PLN-C",
                "code": "C",
                "plan_type": "substitute",
                "title": "Approved Brand Substitution (Havells)",
                "summary": "Fulfil 8 Crompton + 7 Havells Equivalent Fans + 20 LED Bulbs tomorrow with 50% advance payment.",
                "steps": [
                    {"label": "Substitute 7 Fans", "detail": "Use 7 FAN-HAV-48 from Warehouse A"},
                    {"label": "Advance Gate", "detail": "50% UPI advance required before loading"},
                ],
                "margin_pct": 16.5,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 79,
                "proposed_quantities": {"ITM-1": 15, "ITM-2": 20},
                "suggested_discount_pct": 1,
            },
        ],
        approved_quantities_json={"ITM-1": 8, "ITM-2": 20},
        credit_flag="risk",
        credit_reason="₹84,000 outstanding for 47 days against ₹1,00,000 Khata limit",
        created_at=datetime(2026, 12, 4, 10, 42, tzinfo=timezone.utc),
    )
    db.add(o1)
    db.flush()
    db.add_all([
        OrderItem(
            order_id=o1.id,
            item_code="ITM-1",
            product_id=p1.id,
            sku_code=p1.sku_code,
            sku_text="15 fans",
            matched_name=p1.name,
            alias_used='"fans" → Buyer #KH-204 Alias Memory',
            qty_requested=15,
            qty_approved=8,
            qty_reserved=0,
            unit_price_paise=p1.unit_price_paise,
            gst_rate_bps=1800,
            confidence_bps=9800,
            ambiguous=False,
            note="7 units short of requested 15",
        ),
        OrderItem(
            order_id=o1.id,
            item_code="ITM-2",
            product_id=p2.id,
            sku_code=p2.sku_code,
            sku_text="20 LED bulbs",
            matched_name=p2.name,
            alias_used='"LED bulbs" → Buyer #KH-204 Alias Memory',
            qty_requested=20,
            qty_approved=20,
            qty_reserved=0,
            unit_price_paise=p2.unit_price_paise,
            gst_rate_bps=1800,
            confidence_bps=9600,
            ambiguous=False,
        ),
    ])
    db.add_all([
        ExecutionEvent(event_key="ev-1", order_id=o1.id, step="extract_order", detail="Kanglish NLP parsed 2 items (96% avg conf)", status="done", ts_display="10:42:02", idempotency_key="idem-8941-ext"),
        ExecutionEvent(event_key="ev-2", order_id=o1.id, step="match_customer_memory", detail="Matched #KH-204 aliases for fans & LED bulbs", status="done", ts_display="10:42:03", idempotency_key="idem-8941-mem"),
        ExecutionEvent(event_key="ev-3", order_id=o1.id, step="check_inventory_khata", detail="7 fans short · Khata 47d overdue flagged", status="done", ts_display="10:42:04", idempotency_key="idem-8941-chk"),
        ExecutionEvent(event_key="ev-4", order_id=o1.id, step="owner_approval", detail="Enquiry waiting for owner sign-off", status="attempted", ts_display="10:42:05", idempotency_key="idem-8941-app"),
    ])

    o2 = Order(
        shop_id=shop.id,
        order_code="ORD-8942",
        customer_id=ganesh.id,
        idempotency_key="seed-ORD-8942",
        execution_idempotency_key="idem-ORD-8942-commit",
        raw_message="Bhaiya, 12 ceiling fans aur 30 modular switches bhej do kal subah tak.",
        translated_message="Brother, send 12 ceiling fans and 30 modular switches by tomorrow morning.",
        language="hi-en",
        confidence_bps=9700,
        delivery_requested="Tomorrow (8:00 AM)",
        delivery_window="Tomorrow 8:00 AM",
        status="approved",
        selected_plan_id="PLN-2A",
        discount_bps=300,
        subtotal_paise=2235000,
        discount_paise=67050,
        taxable_paise=2167950,
        gst_paise=390231,
        total_paise=2558181,
        plans_json=[
            {
                "id": "PLN-2A",
                "code": "A",
                "plan_type": "full",
                "title": "Full Express Dispatch (3% Trade Discount)",
                "summary": "Reserve all 12 Fans + 30 Switches for morning van route.",
                "steps": [{"label": "Reserve All", "detail": "42 units locked in PostgreSQL"}],
                "margin_pct": 21.0,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 98,
                "proposed_quantities": {"ITM-3": 12, "ITM-4": 30},
                "suggested_discount_pct": 3,
            },
            {
                "id": "PLN-2B",
                "code": "B",
                "plan_type": "upi_discount",
                "title": "Cash-Discount UPI Settlement",
                "summary": "Extra 1% discount for instant UPI clearance upon dispatch.",
                "steps": [{"label": "UPI Link", "detail": "Auto-send payment link on WhatsApp"}],
                "margin_pct": 20.0,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 89,
                "proposed_quantities": {"ITM-3": 12, "ITM-4": 30},
                "suggested_discount_pct": 4,
            },
            {
                "id": "PLN-2C",
                "code": "C",
                "plan_type": "standard_credit",
                "title": "Standard Credit Terms (No Discount)",
                "summary": "Full list pricing on 30-day credit ledger.",
                "steps": [{"label": "Ledger Debit", "detail": "Update Khata balance after POD"}],
                "margin_pct": 22.8,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 83,
                "proposed_quantities": {"ITM-3": 12, "ITM-4": 30},
                "suggested_discount_pct": 0,
            },
        ],
        approved_quantities_json={"ITM-3": 12, "ITM-4": 30},
        credit_flag="ok",
        credit_reason="Only 14.6% credit limit utilized; 14-day average settlement",
        is_executed=True,
        executed_at=datetime(2026, 12, 4, 9, 16, 12, tzinfo=timezone.utc),
        created_at=datetime(2026, 12, 4, 9, 15, tzinfo=timezone.utc),
    )
    db.add(o2)
    db.flush()
    db.add_all([
        OrderItem(
            order_id=o2.id,
            item_code="ITM-3",
            product_id=p1.id,
            sku_code=p1.sku_code,
            sku_text="12 ceiling fans",
            matched_name=p1.name,
            alias_used='"ceiling fans" → Exact SKU match',
            qty_requested=12,
            qty_approved=12,
            qty_reserved=4,
            unit_price_paise=p1.unit_price_paise,
            gst_rate_bps=1800,
            confidence_bps=9900,
        ),
        OrderItem(
            order_id=o2.id,
            item_code="ITM-4",
            product_id=p4.id,
            sku_code=p4.sku_code,
            sku_text="30 modular switches",
            matched_name=p4.name,
            alias_used='"modular switches" → Buyer #KH-118 Alias',
            qty_requested=30,
            qty_approved=30,
            qty_reserved=15,
            unit_price_paise=p4.unit_price_paise,
            gst_rate_bps=1800,
            confidence_bps=9500,
        ),
    ])
    db.add_all([
        ExecutionEvent(event_key="ev-21", order_id=o2.id, step="extract_order", detail="Hinglish NLP parsed 2 items", status="done", ts_display="09:15:01", idempotency_key="idem-8942-ext"),
        ExecutionEvent(event_key="ev-22", order_id=o2.id, step="check_inventory_khata", detail="All units in stock · Healthy Khata", status="done", ts_display="09:15:02", idempotency_key="idem-8942-chk"),
        ExecutionEvent(event_key="ev-23", order_id=o2.id, step="owner_approval", detail="Owner approved Plan A", status="done", ts_display="09:16:10", idempotency_key="idem-8942-app"),
        ExecutionEvent(event_key="ev-24", order_id=o2.id, step="reserve_stock_saga", detail="Inventory reserved & quotation dispatched", status="done", ts_display="09:16:12", idempotency_key="idem-ORD-8942-commit"),
    ])
    create_or_update_quotation(db, o2, status="issued")

    o3 = Order(
        shop_id=shop.id,
        order_code="ORD-8943",
        customer_id=kaveri.id,
        idempotency_key="seed-ORD-8943",
        raw_message="Namaskara, 25 stabilizers beku urgent, credit mele haaki.",
        translated_message="Hello, need 25 voltage stabilizers urgently, put it on credit.",
        language="kn",
        confidence_bps=7800,
        delivery_requested="Today (Urgent)",
        delivery_window="Same Day (Subject to UPI)",
        status="failed_recovery",
        selected_plan_id="PLN-3A",
        discount_bps=0,
        subtotal_paise=6125000,
        discount_paise=0,
        taxable_paise=6125000,
        gst_paise=1102500,
        total_paise=7227500,
        plans_json=[
            {
                "id": "PLN-3A",
                "code": "A",
                "plan_type": "advance_gate",
                "title": "UPI Advance Release (₹35k Overdue Settlement)",
                "summary": "Hold loading until ₹35,000 overdue Khata clears via UPI.",
                "steps": [{"label": "Collect ₹35k", "detail": "Send Kannada WhatsApp payment link"}],
                "margin_pct": 19.2,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 91,
                "proposed_quantities": {"ITM-5": 25},
                "suggested_discount_pct": 0,
            },
            {
                "id": "PLN-3B",
                "code": "B",
                "plan_type": "capped",
                "title": "Capped 10-Unit Trial Dispatch",
                "summary": "Release 10 units on 7-day PDC cheque while holding remaining 15 units.",
                "steps": [{"label": "Cap Qty", "detail": "Reserve 10 STB-VG-4K"}],
                "margin_pct": 18.0,
                "delay_days": 1,
                "credit_risk": "medium",
                "score": 80,
                "proposed_quantities": {"ITM-5": 10},
                "suggested_discount_pct": 0,
            },
            {
                "id": "PLN-3C",
                "code": "C",
                "plan_type": "hold",
                "title": "Hold Order & Escalate to Owner Call",
                "summary": "Zero credit exposure; notify buyer politely in Kannada.",
                "steps": [{"label": "Hold Order", "detail": "No inventory locked"}],
                "margin_pct": 0,
                "delay_days": 0,
                "credit_risk": "low",
                "score": 54,
                "proposed_quantities": {"ITM-5": 0},
                "suggested_discount_pct": 0,
            },
        ],
        approved_quantities_json={"ITM-5": 25},
        credit_flag="risk",
        credit_reason="₹96,500 / ₹1,00,000 limit used (63 days overdue)",
        created_at=datetime(2026, 12, 4, 8, 5, tzinfo=timezone.utc),
    )
    db.add(o3)
    db.flush()
    db.add(
        OrderItem(
            order_id=o3.id,
            item_code="ITM-5",
            product_id=p5.id,
            sku_code=p5.sku_code,
            sku_text="25 stabilizers",
            matched_name=p5.name,
            alias_used='"stabilizers" → Ambiguous rating (assumed 4kVA)',
            qty_requested=25,
            qty_approved=25,
            qty_reserved=0,
            unit_price_paise=p5.unit_price_paise,
            gst_rate_bps=1800,
            confidence_bps=7200,
            ambiguous=True,
            note="Confirm 4kVA vs 5kVA before loading",
        )
    )
    db.add_all([
        ExecutionEvent(event_key="ev-31", order_id=o3.id, step="extract_order", detail="Kannada voice STT transcribed (78% conf)", status="done", ts_display="08:05:03", idempotency_key="idem-8943-ext"),
        ExecutionEvent(event_key="ev-32", order_id=o3.id, step="check_inventory_khata", detail="Khata limit 96.5% · 63d overdue", status="done", ts_display="08:05:04", idempotency_key="idem-8943-chk"),
        ExecutionEvent(event_key="ev-33", order_id=o3.id, step="reserve_stock_saga", detail="Worker timeout mid-transaction (simulated crash)", status="failed", ts_display="08:06:11", idempotency_key="idem-8943-res", retryable=True),
    ])

    db.commit()
