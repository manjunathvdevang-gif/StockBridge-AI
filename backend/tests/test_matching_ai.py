from app.ai.gemini_client import fallback_extract_order
from app.models import Customer, Product
from app.services.matching import resolve_product, save_customer_alias
from tests.conftest import login_headers


def test_kannada_code_mixed_extraction_and_enquiry_not_confirmed(client):
    ravi_headers = login_headers(client, "ravi@demo.com")
    resp = client.post(
        "/api/customer/enquiries",
        headers=ravi_headers,
        json={"message": "Anna, 15 fan mattu 20 LED bulb, naale bekku."},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["is_confirmed"] is False
    assert "owner approval" in data["acknowledgement"].lower()
    ord_data = data["order"]
    assert ord_data["status"] == "awaiting_approval"
    assert ord_data["lang"] in ("kn", "kn-en")
    assert len(ord_data["items"]) == 2
    assert ord_data["items"][0]["qty_requested"] == 15
    assert ord_data["items"][0]["sku_code"] == "FAN-CROM-48"
    assert ord_data["items"][1]["qty_requested"] == 20
    assert ord_data["items"][1]["sku_code"] == "LED-PHIL-9W"


def test_hindi_fallback_extraction():
    res = fallback_extract_order("Bhaiya, 12 ceiling fans aur 30 modular switches bhej do kal")
    assert res.language == "hi-en"
    assert res.delivery == "tomorrow"
    assert len(res.items) == 2
    assert res.items[0].qty == 12
    assert res.items[1].qty == 30


def test_uncertain_extraction_returns_clear_422(client):
    ravi_headers = login_headers(client, "ravi@demo.com")
    resp = client.post(
        "/api/customer/enquiries",
        headers=ravi_headers,
        json={"message": "hello please check stock"},
    )
    assert resp.status_code == 422


def test_rapidfuzz_ambiguous_returns_top3_and_owner_alias_learns(test_db_session):
    db, _ = test_db_session
    cust = db.query(Customer).filter(Customer.customer_code == "KH-204").first()

    # Exact SKU
    exact = resolve_product(db, cust.shop_id, cust.id, "STB-VG-4K")
    assert exact.matched is not None
    assert exact.ambiguous is False
    assert exact.matched.sku_code == "STB-VG-4K"

    # Ambiguous query -> does not silently lock uncertain item, returns top 3 candidates
    amb = resolve_product(db, cust.shop_id, cust.id, "electrical item xyz")
    assert amb.ambiguous is True
    assert len(amb.candidates) == 3

    # Owner saves customer-specific alias -> future lookup resolves cleanly
    target_prod = db.query(Product).filter(Product.sku_code == "CAB-POL-15").first()
    save_customer_alias(db, cust.shop_id, cust.id, "red coil", target_prod.id)
    db.commit()

    learned = resolve_product(db, cust.shop_id, cust.id, "red coil")
    assert learned.matched is not None
    assert learned.ambiguous is False
    assert learned.matched.sku_code == "CAB-POL-15"
