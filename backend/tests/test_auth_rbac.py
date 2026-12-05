from tests.conftest import login_headers


def test_login_and_me(client):
    bad = client.post("/api/auth/login", json={"email": "owner@demo.com", "password": "wrong"})
    assert bad.status_code == 401

    headers = login_headers(client, "owner@demo.com")
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "owner"
    assert me.json()["email"] == "owner@demo.com"


def test_unauthenticated_api_endpoints_blocked(client):
    assert client.get("/api/customer/orders").status_code == 401
    assert client.get("/api/owner/orders").status_code == 401
    assert client.get("/api/ledger/KH-204").status_code == 401
    assert client.post("/api/payments/record", json={
        "customer_code": "KH-204",
        "amount_paise": 10000,
        "provider_ref": "UPI-TEST-1",
    }).status_code == 401


def test_customer_data_isolation(client):
    ravi_headers = login_headers(client, "ravi@demo.com")
    hindi_headers = login_headers(client, "hindi@demo.com")

    # Ravi sees only KH-204 orders
    ravi_orders = client.get("/api/customer/orders", headers=ravi_headers)
    assert ravi_orders.status_code == 200
    assert all(o["customer_id"] == "KH-204" for o in ravi_orders.json())

    # Ravi cannot access ORD-8942 (belongs to KH-118)
    cross_order = client.get("/api/customer/orders/ORD-8942", headers=ravi_headers)
    assert cross_order.status_code == 403

    # Hindi customer cannot access Ravi's ledger
    cross_ledger = client.get("/api/ledger/KH-204", headers=hindi_headers)
    assert cross_ledger.status_code == 403

    # Ravi can access his own ledger
    own_ledger = client.get("/api/ledger/KH-204", headers=ravi_headers)
    assert own_ledger.status_code == 200
    assert own_ledger.json()["outstanding_paise"] == 8400000


def test_role_permissions_customer_and_staff(client):
    ravi_headers = login_headers(client, "ravi@demo.com")
    staff_headers = login_headers(client, "staff@demo.com")

    # Customer cannot access owner endpoints or approve/edit inventory
    assert client.get("/api/owner/orders", headers=ravi_headers).status_code == 403
    assert client.post("/orders/ORD-8941/approve", json={"planId": "PLN-A", "action": "approve"}, headers=ravi_headers).status_code == 403
    assert client.post("/products", json={
        "sku_code": "TEST-1",
        "name": "Test Item",
        "category": "Fans",
        "aliases": ["test"],
        "unit_price": 100,
        "gst_rate": 18,
        "stock_on_hand": 10,
        "stock_reserved": 0,
        "reorder_level": 2,
        "margin_pct": 15,
    }, headers=ravi_headers).status_code == 403

    # Staff can view owner orders and manage inventory, but CANNOT approve orders or change policy
    assert client.get("/api/owner/orders", headers=staff_headers).status_code == 200
    assert client.post("/api/owner/orders/ORD-8941/approve", json={"planId": "PLN-A", "action": "approve"}, headers=staff_headers).status_code == 403
    assert client.patch("/api/owner/policy", json={"overdue_threshold_days": 60, "auto_reject_overdue": False}, headers=staff_headers).status_code == 403
