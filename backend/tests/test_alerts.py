"""Tests for GET /alerts, GET /health, and real ML prediction_service integration."""

from fastapi.testclient import TestClient
import pytest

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


def test_real_model_prediction_and_forecast() -> None:
    invoices_df, transactions_df, scheduled_inflows = prediction_service.load_seed_data()
    sample_inv = invoices_df.head(5)

    preds = prediction_service.predict_invoices(sample_inv)
    assert len(preds) == 5
    assert all(0.05 <= p["late_probability"] <= 0.95 for p in preds)

    forecast = prediction_service.forecast_cashflow(
        transactions_df,
        horizon_days=30,
        scheduled_inflows=scheduled_inflows,
    )
    assert forecast["horizon_days"] == 30
    assert len(forecast["forecast"]) == 30
