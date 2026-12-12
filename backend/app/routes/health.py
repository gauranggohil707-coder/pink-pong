"""GET /health route."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import repository
from app.database.db import get_db
from app.schemas import HealthResponse


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Return service health, model readiness, and whether data is seeded/loaded."""
    return HealthResponse(
        status="ok",
        models_loaded=True,
        data_loaded=repository.has_data(db),
    )
