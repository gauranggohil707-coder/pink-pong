"""FastAPI application factory, CORS configuration, exception handling, and startup seeding."""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import models as auth_models  # noqa: F401
from app.auth.models import User
from app.auth.router import router as auth_router
from app.auth.security import hash_password, utc_now_iso
from app.chatbot import models as chatbot_models  # noqa: F401
from app.chatbot.router import router as chatbot_router
from app.config import settings
from app.database import models  # noqa: F401 - ensures ORM tables register on Base.metadata
from app.database import repository
from app.database.db import SessionLocal, engine, ensure_schema_migrated
from app.routes import alerts, dashboard, forecast, health, invoices, settings as settings_route, upload
from app.services import prediction_service


logger = logging.getLogger(__name__)


def ensure_demo_owner(db: Session) -> User:
    """Ensure a demo owner account exists for initial seeded workspace data."""
    first_user = db.execute(select(User).order_by(User.id.asc()).limit(1)).scalar_one_or_none()
    if first_user is not None:
        return first_user

    demo_user = User(
        email="demo@cashflowagent.in",
        full_name="Aarav Mehta",
        business_name="Cash-Flow Agent Demo SME",
        role="owner",
        hashed_password=hash_password("CashFlowDemo#2026"),
        failed_attempts=0,
        locked_until=None,
        created_at=utc_now_iso(),
    )
    db.add(demo_user)
    db.commit()
    db.refresh(demo_user)
    return demo_user


def seed_database_if_empty(db: Session, owner_id: int | None = None) -> None:
    """Populate database with the real dataset and LightGBM predictions when empty."""
    if owner_id is None:
        owner_id = ensure_demo_owner(db).id

    if repository.has_data(db, owner_id=owner_id):
        return

    invoices_df, transactions_df, scheduled_inflows = prediction_service.load_seed_data()

    repository.save_invoices(db, invoices_df, owner_id=owner_id)
    repository.save_transactions(db, transactions_df, owner_id=owner_id)

    predictions = prediction_service.predict_invoices(invoices_df)
    repository.replace_predictions(db, predictions, owner_id=owner_id)

    forecast_data = prediction_service.forecast_cashflow(
        transactions_df,
        horizon_days=90,
        scheduled_inflows=scheduled_inflows,
        currency="INR",
    )
    repository.replace_forecast(db, forecast_data, owner_id=owner_id)
    logger.info(
        "Seeded database with %d real invoices and 90-day ML-backed forecast for owner_id=%s.",
        len(invoices_df),
        owner_id,
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_schema_migrated(engine)
    db = SessionLocal()
    try:
        seed_database_if_empty(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title="SME Cash Flow Agent API",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_cors_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error while processing %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "Something went wrong. Please try again."},
        )

    application.include_router(health.router)
    application.include_router(auth_router)
    application.include_router(chatbot_router)
    application.include_router(settings_route.router)
    application.include_router(dashboard.router)
    application.include_router(upload.router)
    application.include_router(forecast.router)
    application.include_router(invoices.router)
    application.include_router(alerts.router)

    return application


app = create_app()
