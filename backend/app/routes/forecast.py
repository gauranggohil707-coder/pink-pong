"""GET /forecast route."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import repository
from app.database.db import get_db
from app.schemas import ForecastResponse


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
    return ForecastResponse(**data)
