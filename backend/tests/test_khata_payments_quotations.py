from tests.conftest import login_headers


def test_payment_recording_and_duplicate_prevention(client):
    owner_headers = login_headers(client, "owner@demo.com")

    pay1 = client.post(
        "/api/payments/record",
        headers=owner_headers,
        json={
            "customer_code": "KH-204",
            "amount_paise": 1000000,  # ₹10,000
            "method": "upi",
            "provider_ref": "UPI-REF-9001",
            "notes": "Partial settlement",
        },
    )
    assert pay1.status_code == 200
    assert pay1.json()["status"] == "recorded"
    assert pay1.json()["balance_paise"] == 7400000  # ₹74,000 remaining

    # Duplicate provider_ref ignored safely
    pay_dup = client.post(
        "/api/payments/record",
        headers=owner_headers,
        json={
            "customer_code": "KH-204",
            "amount_paise": 1000000,
            "method": "upi",
            "provider_ref": "UPI-REF-9001",
        },
    )
    assert pay_dup.status_code == 200
    assert pay_dup.json()["status"] == "duplicate_ignored"
    assert pay_dup.json()["balance_paise"] == 7400000


def test_overdue_report_and_reminder_draft_not_sent(client):
    owner_headers = login_headers(client, "owner@demo.com")

    overdue = client.get("/api/owner/customers/overdue?min_days=40", headers=owner_headers)
    assert overdue.status_code == 200
    codes = {c["customer_code"] for c in overdue.json()}
    assert "KH-204" in codes
    assert "KH-309" in codes

    draft = client.post("/api/owner/customers/KH-204/reminder-draft", headers=owner_headers)
    assert draft.status_code == 200
    assert draft.json()["sent"] is False
    assert draft.json()["language"] == "kn"


def test_quotation_json_and_pdf_generation(client):
    owner_headers = login_headers(client, "owner@demo.com")
    q_json = client.get("/api/quotations/ORD-8942", headers=owner_headers)
    assert q_json.status_code == 200
    assert q_json.json()["quotation_code"] == "QT-8942"

    q_pdf = client.get("/api/quotations/ORD-8942/pdf", headers=owner_headers)
    assert q_pdf.status_code == 200
    assert q_pdf.headers["content-type"] == "application/pdf"
    assert q_pdf.content.startswith(b"%PDF-1.4")
