"""POST /upload and sample-dataset routes scoped to the authenticated owner."""

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse
import pandas as pd
from sqlalchemy.orm import Session

from app.auth.dependencies import require_owner, verify_csrf
from app.auth.models import User
from app.database import repository
from app.database.db import get_db
from app.schemas import UploadResponse, ValidationErrorResponse
from app.services import prediction_service
from app.services.csv_validation import (
    CsvValidationError,
    validate_invoices_csv,
    validate_transactions_csv,
)


router = APIRouter(tags=["upload"])


@router.post(
    "/upload",
    response_model=UploadResponse,
    responses={422: {"model": ValidationErrorResponse}},
)
async def upload_data(
    invoices: UploadFile = File(...),
    transactions: UploadFile = File(...),
    current_user: User = Depends(require_owner),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> UploadResponse | JSONResponse:
    """Validate uploaded CSV files, store them for current_user, and compute ML forecast."""
    invoices_bytes = await invoices.read()
    transactions_bytes = await transactions.read()

    try:
        invoices_df = validate_invoices_csv(
            invoices_bytes, filename=invoices.filename or "invoices.csv"
        )
        transactions_df = validate_transactions_csv(
            transactions_bytes, filename=transactions.filename or "transactions.csv"
        )
    except CsvValidationError as exc:
        return JSONResponse(
            status_code=422,
            content={"detail": exc.detail, "errors": exc.errors},
        )

    owner_id = current_user.id
    invoices_count = repository.save_invoices(db, invoices_df, owner_id=owner_id)
    transactions_days = repository.save_transactions(db, transactions_df, owner_id=owner_id)

    predictions = prediction_service.predict_invoices(invoices_df)
    repository.replace_predictions(db, predictions, owner_id=owner_id)

    # Aggregate ML-predicted collection inflows for unpaid invoices
    pred_df = pd.DataFrame(predictions)
    unpaid = invoices_df[invoices_df["paid_date"].isna()]
    scheduled_inflows: dict[str, float] | None = None
    if not unpaid.empty and not pred_df.empty:
        merged = unpaid.merge(
            pred_df[["invoice_id", "expected_pay_date"]],
            on="invoice_id",
            how="left",
        )
        grouped = merged.groupby("expected_pay_date")["amount"].sum().to_dict()
        scheduled_inflows = {str(k): float(v) for k, v in grouped.items()}

    forecast_data = prediction_service.forecast_cashflow(
        transactions_df,
        horizon_days=90,
        scheduled_inflows=scheduled_inflows,
        currency="INR",
    )
    repository.replace_forecast(db, forecast_data, owner_id=owner_id)

    return UploadResponse(
        status="ok",
        invoices_count=invoices_count,
        transactions_days=transactions_days,
    )


@router.post("/api/data/load-sample", response_model=UploadResponse)
def load_sample_dataset(
    current_user: User = Depends(require_owner),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> UploadResponse:
    """Populate the authenticated owner's workspace with the seeded real dataset."""
    invoices_df, transactions_df, scheduled_inflows = prediction_service.load_seed_data()
    owner_id = current_user.id

    invoices_count = repository.save_invoices(db, invoices_df, owner_id=owner_id)
    transactions_days = repository.save_transactions(db, transactions_df, owner_id=owner_id)

    predictions = prediction_service.predict_invoices(invoices_df)
    repository.replace_predictions(db, predictions, owner_id=owner_id)

    forecast_data = prediction_service.forecast_cashflow(
        transactions_df,
        horizon_days=90,
        scheduled_inflows=scheduled_inflows,
        currency="INR",
    )
    repository.replace_forecast(db, forecast_data, owner_id=owner_id)

    return UploadResponse(
        status="ok",
        invoices_count=invoices_count,
        transactions_days=transactions_days,
    )
