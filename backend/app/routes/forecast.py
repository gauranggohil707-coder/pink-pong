"""GET /forecast route."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.database import repository
from app.database.db import get_db
from app.schemas import ForecastResponse
from app.services import prediction_service


router = APIRouter(tags=["forecast"])


@router.get("/forecast", response_model=ForecastResponse)
def get_forecast(
    days: int = Query(default=30, ge=1, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ForecastResponse:
    """Return cash-flow forecast points and alerts within the requested horizon."""
    owner_id = current_user.id
    data = repository.get_forecast(db, owner_id=owner_id, days=days)
    if data is None:
        raise HTTPException(status_code=404, detail="Upload data first")

    # If stored forecast has fewer points than requested (e.g. legacy 30-day DB), extend to 90 days
    if len(data["forecast"]) < days:
        tx_df = repository.get_transactions_df(db, owner_id=owner_id)
        scheduled_inflows = repository.get_scheduled_inflows(db, owner_id=owner_id)
        rebuilt = prediction_service.forecast_cashflow(
            tx_df,
            horizon_days=90,
            scheduled_inflows=scheduled_inflows or None,
            currency="INR",
        )
        repository.replace_forecast(db, rebuilt, owner_id=owner_id)
        data = repository.get_forecast(db, owner_id=owner_id, days=days) or data

    return ForecastResponse(**data)
