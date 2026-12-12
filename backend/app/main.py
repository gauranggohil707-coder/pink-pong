"""FastAPI application factory, CORS configuration, exception handling, and startup seeding."""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import models  # noqa: F401 - ensures ORM tables register on Base.metadata
from app.database import repository
from app.database.db import Base, SessionLocal, engine
from app.routes import alerts, forecast, health, invoices, upload
from app.services import prediction_service


logger = logging.getLogger(__name__)


def seed_database_if_empty(db: Session) -> None:
    """Populate database with the real dataset and LightGBM predictions when empty."""
    if repository.has_data(db):
        return

    invoices_df, transactions_df, scheduled_inflows = prediction_service.load_seed_data()

    repository.save_invoices(db, invoices_df)
    repository.save_transactions(db, transactions_df)

    predictions = prediction_service.predict_invoices(invoices_df)
    repository.replace_predictions(db, predictions)

    forecast_data = prediction_service.forecast_cashflow(
        transactions_df,
        horizon_days=90,
        scheduled_inflows=scheduled_inflows,
        currency="USD",
    )
    repository.replace_forecast(db, forecast_data)
    logger.info(
        "Seeded database with %d real invoices and 90-day ML-backed forecast.",
        len(invoices_df),
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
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
        allow_origins=settings.CORS_ORIGINS,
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
    application.include_router(upload.router)
    application.include_router(forecast.router)
    application.include_router(invoices.router)
    application.include_router(alerts.router)

    return application


app = create_app()
