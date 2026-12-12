"""GET /health route."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import repository
from app.database.db import get_db
from app.schemas import HealthResponse
from app.services import prediction_service


router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Return service health, ML model readiness, and whether data is loaded."""
    models_ready = False
    try:
        real_ml = prediction_service._load_real_model()
        models_ready = real_ml.load_model() is not None
    except Exception:
        models_ready = False

    return HealthResponse(
        status="ok",
        models_loaded=models_ready,
        data_loaded=repository.has_data(db),
    )
