"""GET /invoices/risk route."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import repository
from app.database.db import get_db
from app.schemas import InvoiceRisk


router = APIRouter(tags=["invoices"])


@router.get("/invoices/risk", response_model=list[InvoiceRisk])
def get_invoices_risk(
    limit: int = Query(default=50, ge=1, le=10000),
    sort: str = Query(default="risk"),
    db: Session = Depends(get_db),
) -> list[InvoiceRisk]:
    """Return unpaid invoices sorted by late-payment risk."""
    if not repository.has_data(db):
        raise HTTPException(status_code=404, detail="Upload data first")

    items = repository.get_invoices_risk(db, limit=limit, sort_by_risk=(sort == "risk"))
    return [InvoiceRisk(**item) for item in items]
