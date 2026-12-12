"""Tests for GET /forecast endpoint."""

from fastapi.testclient import TestClient


def test_forecast_returns_404_when_empty(client: TestClient) -> None:
    response = client.get("/forecast?days=30")
    assert response.status_code == 404
    assert response.json() == {"detail": "Upload data first"}


def test_forecast_shape_and_horizon_slicing(seeded_client: TestClient) -> None:
    for horizon in (30, 60, 90):
        response = seeded_client.get(f"/forecast?days={horizon}")
        assert response.status_code == 200
        body = response.json()
        assert body["horizon_days"] == horizon
        assert len(body["forecast"]) == horizon
        point = body["forecast"][0]
        assert set(point.keys()) == {"date", "predicted_balance", "lower", "upper"}
        assert point["lower"] <= point["predicted_balance"] <= point["upper"]
        assert isinstance(body["alerts"], list)
        for alert in body["alerts"]:
            assert alert["type"] in {"shortfall", "critical"}
            assert set(alert.keys()) == {"type", "date", "message"}


def test_forecast_rejects_out_of_range_days(seeded_client: TestClient) -> None:
    resp_zero = seeded_client.get("/forecast?days=0")
    assert resp_zero.status_code == 422

    resp_over = seeded_client.get("/forecast?days=91")
    assert resp_over.status_code == 422
