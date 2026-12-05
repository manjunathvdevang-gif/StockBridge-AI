import pytest
from fastapi import HTTPException

from app.models import Customer, Product, Shop
from app.services.credit import evaluate_customer_credit
from app.services.inventory import available_stock, reserve_stock
from tests.conftest import login_headers


def test_inventory_math_and_oversell_prevention(test_db_session):
    db, _ = test_db_session
    fan = db.query(Product).filter(Product.sku_code == "FAN-CROM-48").first()
    bulb = db.query(Product).filter(Product.sku_code == "LED-PHIL-9W").first()

    # Prompt seed verification: ceiling fan avail = 8, LED bulb avail = 30
    assert available_stock(fan) == 8
    assert available_stock(bulb) == 30

    # Attempting to reserve more than available fails with 409 Conflict
    with pytest.raises(HTTPException) as exc:
        reserve_stock(db, fan.id, 9)
    assert exc.value.status_code == 409
    assert available_stock(fan) == 8


def test_ravi_credit_calculations_and_policy_non_auto_reject(test_db_session, client):
    db, _ = test_db_session
    shop = db.query(Shop).first()
    ravi = db.query(Customer).filter(Customer.customer_code == "KH-204").first()

    credit = evaluate_customer_credit(db, ravi, shop, pending_order_paise=100000)
    assert credit.outstanding_paise == 8400000  # ₹84,000
    assert credit.credit_limit_paise == 10000000  # ₹1,00,000
    assert credit.available_headroom_paise == 1600000  # ₹16,000
    assert credit.overdue_days == 47
    assert credit.risk_flag == "risk"

    # Overdue customer can still submit an enquiry (not auto-rejected) & receives 3 plans
    ravi_headers = login_headers(client, "ravi@demo.com")
    resp = client.post(
        "/api/customer/enquiries",
        headers=ravi_headers,
        json={"message": "15 ceiling fans and 20 LED bulbs tomorrow"},
    )
    assert resp.status_code == 200
    order = resp.json()["order"]
    assert len(order["facts"]["plans"]) == 3
    assert order["khata"]["outstanding_inr"] == 84000
    assert order["khata"]["overdue_days"] == 47
