from tests.conftest import login_headers


def test_health_endpoints(client):
    r1 = client.get("/health")
    assert r1.status_code == 200
    assert r1.json() == {"status": "healthy", "service": "StockBridge AI Backend"}

    r2 = client.get("/healthz")
    assert r2.status_code == 200
    assert r2.json()["status"] == "healthy"


def test_frontend_compat_orders_products_events_and_voice(client):
    # GET /orders matches frontend Order[] shape
    orders_resp = client.get("/orders")
    assert orders_resp.status_code == 200
    orders = orders_resp.json()
    assert len(orders) >= 3
    first = orders[0]
    for key in ("id", "customer_id", "customer_name", "raw_message", "items", "khata", "facts", "events", "approved_quantities"):
        assert key in first

    # GET /products & POST /products match frontend Product[] shape
    prods_resp = client.get("/products")
    assert prods_resp.status_code == 200
    assert len(prods_resp.json()) >= 5

    upsert_resp = client.post(
        "/products",
        json={
            "sku_code": "CAB-FIN-25",
            "name": "Finolex 2.5sqmm Wire",
            "category": "Cables",
            "aliases": ["2.5 wire", "finolex"],
            "unit_price": 2100,
            "gst_rate": 18,
            "stock_on_hand": 25,
            "stock_reserved": 0,
            "reorder_level": 5,
            "margin_pct": 19.5,
        },
    )
    assert upsert_resp.status_code == 200
    assert upsert_resp.json()["sku_code"] == "CAB-FIN-25"

    # GET /orders/{id}/events?once=true
    ev_resp = client.get("/orders/ORD-8941/events?once=true")
    assert ev_resp.status_code == 200
    assert len(ev_resp.json()) >= 3

    # POST /voice creates enquiry & returns transcript + reply_text
    voice_resp = client.post(
        "/voice",
        data={"customer_id": "KH-204"},
        files={"audio": ("voice.webm", b"dummy-audio", "audio/webm")},
    )
    assert voice_resp.status_code == 200
    assert "transcript" in voice_resp.json()
    assert "reply_text" in voice_resp.json()

    # POST /orders/{id}/approve compat endpoint supports reject -> on_hold
    hold_resp = client.post(
        "/orders/ORD-8941/approve",
        json={"orderId": "ORD-8941", "planId": "PLN-A", "action": "reject"},
    )
    assert hold_resp.status_code == 200
    assert hold_resp.json()["status"] == "on_hold"


def test_customer_cart_order_and_owner_alias_resolve(client):
    ravi_headers = login_headers(client, "ravi@demo.com")
    owner_headers = login_headers(client, "owner@demo.com")

    cart_resp = client.post(
        "/api/customer/orders",
        headers=ravi_headers,
        json={
            "items": [{"sku_code": "LED-PHIL-9W", "qty": 5}],
            "delivery_requested": "Tomorrow",
            "notes": "Urgent counter stock",
        },
    )
    assert cart_resp.status_code == 200
    assert cart_resp.json()["is_confirmed"] is False
    order_code = cart_resp.json()["order"]["id"]

    # Customer can see their quotations & payments
    assert client.get("/api/customer/payments", headers=ravi_headers).status_code == 200
    assert client.get("/api/customer/quotations", headers=ravi_headers).status_code == 200

    # Owner resolves ORD-8943 ambiguous item & saves alias
    resolve_resp = client.post(
        "/api/owner/orders/ORD-8943/items/ITM-5/resolve",
        headers=owner_headers,
        json={"sku_code": "STB-VG-4K", "save_alias": True},
    )
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["items"][0]["ambiguous"] is False
    assert order_code.startswith("ORD-")
