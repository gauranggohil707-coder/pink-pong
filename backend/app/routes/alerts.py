"""GET /alerts route."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.database import repository
from app.database.db import get_db
from app.schemas import AlertsResponse


router = APIRouter(tags=["alerts"])


@router.get("/alerts", response_model=AlertsResponse)
def get_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertsResponse:
    """Return all active cash-flow alerts for the current user."""
    owner_id = current_user.id
    if not repository.has_data(db, owner_id=owner_id):
        raise HTTPException(status_code=404, detail="Upload data first")

    alerts = repository.get_alerts(db, owner_id=owner_id)
    return AlertsResponse(alerts=alerts)
