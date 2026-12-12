"""GET /forecast route."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import repository
from app.database.db import get_db
from app.schemas import ForecastResponse
from app.services import prediction_service


router = APIRouter(tags=["forecast"])


@router.get("/forecast", response_model=ForecastResponse)
def get_forecast(
    days: int = Query(default=30, ge=1, le=90),
    db: Session = Depends(get_db),
) -> ForecastResponse:
    """Return cash-flow forecast points and alerts within the requested horizon."""
    data = repository.get_forecast(db, days=days)
    if data is None:
        raise HTTPException(status_code=404, detail="Upload data first")

    # If stored forecast has fewer points than requested (e.g. legacy 30-day DB), extend to 90 days
    if len(data["forecast"]) < days:
        tx_df = repository.get_transactions_df(db)
        scheduled_inflows = repository.get_scheduled_inflows(db)
        rebuilt = prediction_service.forecast_cashflow(
            tx_df,
            horizon_days=90,
            scheduled_inflows=scheduled_inflows or None,
            currency="INR",
        )
        repository.replace_forecast(db, rebuilt)
        data = repository.get_forecast(db, days=days) or data

    return ForecastResponse(**data)
