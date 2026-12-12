"""Tests for GET /alerts, GET /health, and USE_REAL_MODEL fallback."""

from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.mock_data import generate_seed_invoices, generate_seed_transactions
from app.services import prediction_service


def test_alerts_404_when_empty(client: TestClient) -> None:
    response = client.get("/alerts")
    assert response.status_code == 404
    assert response.json() == {"detail": "Upload data first"}


def test_alerts_and_health_shape(seeded_client: TestClient) -> None:
    alerts_resp = seeded_client.get("/alerts")
    assert alerts_resp.status_code == 200
    alerts_body = alerts_resp.json()
    assert "alerts" in alerts_body
    assert len(alerts_body["alerts"]) >= 1
    for alert in alerts_body["alerts"]:
        assert alert["type"] in {"shortfall", "critical"}
        assert set(alert.keys()) == {"type", "date", "message"}

    health_resp = seeded_client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json() == {
        "status": "ok",
        "models_loaded": True,
        "data_loaded": True,
    }


def test_use_real_model_missing_module_falls_back_to_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "USE_REAL_MODEL", True)
    invoices_df = generate_seed_invoices().head(5)
    transactions_df = generate_seed_transactions().head(10)

    preds = prediction_service.predict_invoices(invoices_df)
    assert len(preds) == 5
    assert all(0.05 <= p["late_probability"] <= 0.95 for p in preds)

    forecast = prediction_service.forecast_cashflow(transactions_df, horizon_days=30)
    assert forecast["horizon_days"] == 30
    assert len(forecast["forecast"]) == 30
