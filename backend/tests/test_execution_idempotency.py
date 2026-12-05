from app.models import LedgerEntry, Product, Quotation, SupplierRequest
from tests.conftest import login_headers


def test_approval_idempotency_and_crash_recovery(client, test_db_session):
    db, _ = test_db_session
    owner_headers = login_headers(client, "owner@demo.com")

    # Simulate crash on ORD-8941 -> status becomes failed_recovery, zero stock reserved, zero debit
    crash_resp = client.post(
        "/api/owner/orders/ORD-8941/approve",
        headers=owner_headers,
        json={"planId": "PLN-A", "action": "simulate_crash"},
    )
    assert crash_resp.status_code == 200
    assert crash_resp.json()["status"] == "failed_recovery"

    fan_before = db.query(Product).filter(Product.sku_code == "FAN-CROM-48").first()
    assert fan_before.stock_reserved == 4
    debits_before = db.query(LedgerEntry).filter(LedgerEntry.entry_type == "debit").count()

    # Retry safely with Plan A (8 fans + 20 LED bulbs, 2% discount)
    retry_resp = client.post(
        "/api/owner/orders/ORD-8941/approve",
        headers=owner_headers,
        json={"planId": "PLN-A", "discount": 2, "quantities": {"ITM-1": 8, "ITM-2": 20}, "action": "retry"},
    )
    assert retry_resp.status_code == 200
    body = retry_resp.json()
    assert body["status"] == "partial_dispatch"
    # Deterministic integer-paise math: (8*1650 + 20*110) = 15400 -> -2% = 15092 -> +18% GST = 17808.56
    assert body["facts"]["subtotal_inr"] == 15092
    assert body["facts"]["gst_inr"] == 2716.56
    assert body["facts"]["total_inr"] == 17808.56

    db.expire_all()
    fan_after = db.query(Product).filter(Product.sku_code == "FAN-CROM-48").first()
    assert fan_after.stock_reserved == 12  # 4 + 8 = 12 (0 free)
    assert db.query(LedgerEntry).filter(LedgerEntry.entry_type == "debit").count() == debits_before + 1
    assert db.query(Quotation).filter(Quotation.quotation_code == "QT-8941").first() is not None

    # Second retry / duplicate approve MUST NOT double-reserve stock or double-debit ledger
    dup_resp = client.post(
        "/api/owner/orders/ORD-8941/approve",
        headers=owner_headers,
        json={"planId": "PLN-A", "discount": 2, "quantities": {"ITM-1": 8, "ITM-2": 20}, "action": "approve"},
    )
    assert dup_resp.status_code == 200
    db.expire_all()
    fan_dup = db.query(Product).filter(Product.sku_code == "FAN-CROM-48").first()
    assert fan_dup.stock_reserved == 12
    assert db.query(LedgerEntry).filter(LedgerEntry.entry_type == "debit").count() == debits_before + 1


def test_restock_plan_creates_supplier_request_once(client, test_db_session):
    db, _ = test_db_session
    owner_headers = login_headers(client, "owner@demo.com")

    # Approve ORD-8941 with Plan B (restock shortage of 7 fans)
    resp = client.post(
        "/api/owner/orders/ORD-8941/approve",
        headers=owner_headers,
        json={"planId": "PLN-B", "discount": 0, "quantities": {"ITM-1": 15, "ITM-2": 20}, "action": "approve"},
    )
    assert resp.status_code == 200
    reqs = db.query(SupplierRequest).all()
    assert len(reqs) == 1
    assert reqs[0].sku_code == "FAN-CROM-48"
    assert reqs[0].qty_requested == 7
