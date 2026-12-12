"""GET /alerts route."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import repository
from app.database.db import get_db
from app.schemas import AlertsResponse


router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=AlertsResponse)
def get_alerts(db: Session = Depends(get_db)) -> AlertsResponse:
    """Return all active cash-flow alerts."""
    if not repository.has_data(db):
        raise HTTPException(status_code=404, detail="Upload data first")

    alerts = repository.get_alerts(db)
    return AlertsResponse(alerts=alerts)
