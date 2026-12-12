"""Prediction service swap point between mock_data and the teammate's ml.predict module."""

import logging
from pathlib import Path
import sys
import pandas as pd

from app.config import settings
from app.mock_data import mock_forecast_cashflow, mock_predict_invoices


logger = logging.getLogger(__name__)
REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_real_model():
    """Import teammate's ml.predict module from repo root if available."""
    repo_root_str = str(REPO_ROOT)
    if repo_root_str not in sys.path:
        sys.path.insert(0, repo_root_str)
    import ml.predict as real_predict  # type: ignore[import-not-found]
    return real_predict


def predict_invoices(invoices: pd.DataFrame) -> list[dict]:
    """Predict late payment risk for each invoice."""
    if settings.USE_REAL_MODEL:
        try:
            real_predict = _load_real_model()
            return real_predict.predict_invoices(invoices)
        except Exception as exc:
            logger.warning(
                "USE_REAL_MODEL=True but failed to run ml.predict.predict_invoices (%s); "
                "falling back to mock predictions.",
                exc,
            )
    return mock_predict_invoices(invoices)


def forecast_cashflow(transactions: pd.DataFrame, horizon_days: int = 30) -> dict:
    """Forecast daily cash balance and cash shortfall alerts."""
    if settings.USE_REAL_MODEL:
        try:
            real_predict = _load_real_model()
            return real_predict.forecast_cashflow(transactions, horizon_days=horizon_days)
        except Exception as exc:
            logger.warning(
                "USE_REAL_MODEL=True but failed to run ml.predict.forecast_cashflow (%s); "
                "falling back to mock forecast.",
                exc,
            )
    return mock_forecast_cashflow(transactions, horizon_days=horizon_days)
