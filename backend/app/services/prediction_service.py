"""Prediction service wired directly to the ml.predict LightGBM pipeline and real dataset."""

from __future__ import annotations

from pathlib import Path
import sys
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_real_model():
    """Import ml.predict module from repo root."""
    repo_root_str = str(REPO_ROOT)
    if repo_root_str not in sys.path:
        sys.path.insert(0, repo_root_str)
    import ml.predict as real_predict  # type: ignore[import-not-found]
    return real_predict


def load_seed_data() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float]]:
    """Load the original dataset.csv into backend invoices, transactions, and ML inflows."""
    real_predict = _load_real_model()
    return real_predict.load_real_seed_data()


def predict_invoices(invoices: pd.DataFrame) -> list[dict]:
    """Predict late payment risk and expected payment dates using the LightGBM model."""
    real_predict = _load_real_model()
    return real_predict.predict_invoices(invoices)


def forecast_cashflow(
    transactions: pd.DataFrame,
    horizon_days: int = 30,
    scheduled_inflows: dict[str, float] | None = None,
    currency: str = "USD",
) -> dict:
    """Forecast daily cash balance and shortfall alerts using real flows & ML predictions."""
    real_predict = _load_real_model()
    return real_predict.forecast_cashflow(
        transactions,
        horizon_days=horizon_days,
        scheduled_inflows=scheduled_inflows,
        currency=currency,
    )
