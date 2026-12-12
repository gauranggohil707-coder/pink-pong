"""Tests for GET /invoices/risk endpoint."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Invoice


def test_invoices_risk_404_when_empty(client: TestClient) -> None:
    response = client.get("/invoices/risk")
    assert response.status_code == 404
    assert response.json() == {"detail": "Upload data first"}


def test_invoices_risk_only_unpaid_and_sorted_desc(
    seeded_client: TestClient, db_session: Session
) -> None:
    paid_ids = {
        inv_id
        for (inv_id,) in db_session.execute(
            select(Invoice.invoice_id).where(Invoice.paid_date.is_not(None))
        ).all()
    }
    assert len(paid_ids) > 0

    response = seeded_client.get("/invoices/risk?limit=200&sort=risk")
    assert response.status_code == 200
    items = response.json()
    assert len(items) > 0

    for item in items:
        assert item["invoice_id"] not in paid_ids
        assert set(item.keys()) == {
            "invoice_id",
            "customer",
            "amount",
            "currency",
            "late_probability",
            "expected_pay_date",
            "suggestion",
        }
        assert 0.05 <= item["late_probability"] <= 0.95

    probs = [item["late_probability"] for item in items]
    assert probs == sorted(probs, reverse=True)
