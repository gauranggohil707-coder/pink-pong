"""Tests for POST /upload endpoint."""

from fastapi.testclient import TestClient


VALID_INVOICES_CSV = (
    "invoice_id,customer_id,customer_name,invoice_date,due_date,paid_date,amount,currency,payment_terms_days,type\n"
    "INV-201,CUST-01,ABC Traders,2026-11-01,2026-12-01,,45000,INR,30,B2B\n"
    "INV-202,CUST-02,Sharma Enterprises,2026-11-05,2026-11-20,2026-11-22,72000,INR,15,B2B\n"
    "INV-203,CUST-03,Kaveri Textiles,2026-11-10,2026-12-10,,18500,INR,30,Wholesale\n"
)

VALID_TRANSACTIONS_CSV = (
    "date,inflow,outflow,opening_balance\n"
    "2026-12-01,55000,32000,150000\n"
    "2026-12-02,28000,41000,\n"
    "2026-12-03,42000,19000,\n"
)


def test_upload_success_and_populates_endpoints(client: TestClient) -> None:
    response = client.post(
        "/upload",
        files={
            "invoices": ("invoices.csv", VALID_INVOICES_CSV, "text/csv"),
            "transactions": ("transactions.csv", VALID_TRANSACTIONS_CSV, "text/csv"),
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body == {"status": "ok", "invoices_count": 3, "transactions_days": 3}

    forecast_resp = client.get("/forecast?days=30")
    assert forecast_resp.status_code == 200
    assert len(forecast_resp.json()["forecast"]) == 30

    risk_resp = client.get("/invoices/risk")
    assert risk_resp.status_code == 200
    risks = risk_resp.json()
    assert len(risks) == 2
    assert {item["invoice_id"] for item in risks} == {"INV-201", "INV-203"}


def test_upload_deduplicates_invoice_id_keeping_first(client: TestClient) -> None:
    dup_invoices = (
        "invoice_id,customer_id,customer_name,invoice_date,due_date,paid_date,amount,currency,payment_terms_days,type\n"
        "INV-999,CUST-01,First Customer,2026-11-01,2026-12-01,,50000,INR,30,B2B\n"
        "INV-999,CUST-02,Duplicate Customer,2026-11-02,2026-12-02,,99000,INR,30,B2B\n"
        "INV-1000,CUST-03,Second Unique,2026-11-03,2026-12-03,,25000,INR,30,B2B\n"
    )
    response = client.post(
        "/upload",
        files={
            "invoices": ("invoices.csv", dup_invoices, "text/csv"),
            "transactions": ("transactions.csv", VALID_TRANSACTIONS_CSV, "text/csv"),
        },
    )
    assert response.status_code == 200
    assert response.json()["invoices_count"] == 2

    risks = client.get("/invoices/risk").json()
    inv_999 = next(item for item in risks if item["invoice_id"] == "INV-999")
    assert inv_999["customer"] == "First Customer"
    assert inv_999["amount"] == 50000


def test_upload_bad_csv_returns_422_with_errors_list(client: TestClient) -> None:
    bad_invoices = (
        "invoice_id,customer_id,customer_name,invoice_date,amount,payment_terms_days,type\n"
        "INV-1,CUST-1,Test Co,2026-11-01,10000,30,B2B\n"
    )
    response = client.post(
        "/upload",
        files={
            "invoices": ("invoices.csv", bad_invoices, "text/csv"),
            "transactions": ("transactions.csv", VALID_TRANSACTIONS_CSV, "text/csv"),
        },
    )
    assert response.status_code == 422
    body = response.json()
    assert "Invalid" in body["detail"]
    assert "Missing column: due_date" in body["errors"]
