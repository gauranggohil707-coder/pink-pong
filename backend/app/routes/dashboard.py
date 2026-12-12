"""GET /api/dashboard/summary route aggregating real KPI, customer risk, and ageing metrics."""

from datetime import datetime
from typing import Any
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.chatbot.tools.financial_tools import (
    _as_of_date,
    get_cash_position,
    get_day_zero_date,
    get_expected_collections,
    get_overdue_invoices,
    get_risky_customers,
)
from app.database import repository
from app.database.db import get_db
from app.database.models import Invoice


router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return real summary KPIs, top risky customers, and invoice ageing buckets."""
    owner_id = current_user.id
    if not repository.has_data(db, owner_id=owner_id):
        raise HTTPException(status_code=404, detail="Upload data first")

    cash = get_cash_position(db, owner_id)
    collections_30 = get_expected_collections(db, owner_id, days=30)
    overdue = get_overdue_invoices(db, owner_id)
    day_zero = get_day_zero_date(db, owner_id, horizon_days=90)
    risky_customers = get_risky_customers(db, owner_id, limit=5)

    # Compute receivables ageing grouped by days past invoice_date (0-30d, 31-60d, 61-90d, 90+d)
    as_of_str = _as_of_date(db, owner_id)
    as_of_dt = datetime.strptime(as_of_str[:10], "%Y-%m-%d").date()
    open_invoices = db.execute(
        select(Invoice.invoice_date, Invoice.amount)
        .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
    ).all()

    ageing_totals = {
        "0-30d": 0.0,
        "31-60d": 0.0,
        "61-90d": 0.0,
        "90+d": 0.0,
    }
    ageing_counts = {
        "0-30d": 0,
        "31-60d": 0,
        "61-90d": 0,
        "90+d": 0,
    }
    for inv_date_str, amt in open_invoices:
        inv_dt = datetime.strptime(str(inv_date_str)[:10], "%Y-%m-%d").date()
        age_days = max(0, (as_of_dt - inv_dt).days)
        if age_days <= 30:
            key = "0-30d"
        elif age_days <= 60:
            key = "31-60d"
        elif age_days <= 90:
            key = "61-90d"
        else:
            key = "90+d"
        ageing_totals[key] = round(ageing_totals[key] + float(amt), 2)
        ageing_counts[key] += 1

    ageing_buckets = [
        {"bucket": k, "amount": ageing_totals[k], "count": ageing_counts[k]}
        for k in ("0-30d", "31-60d", "61-90d", "90+d")
    ]
    total_open_receivables = round(sum(ageing_totals.values()), 2)

    # Month-over-month net percentage badge if prior 30d exists
    prior_net = cash.get("prior_30d_net")
    last_net = cash.get("last_30d_net")
    cash_change_pct = None
    if prior_net is not None and abs(prior_net) > 0 and last_net is not None:
        cash_change_pct = round(((last_net - prior_net) / abs(prior_net)) * 100.0, 1)

    return {
        "as_of_date": as_of_str,
        "current_cash": cash.get("current_balance", 0.0),
        "last_30d_net": last_net,
        "prior_30d_net": prior_net,
        "cash_change_pct": cash_change_pct,
        "expected_collections_30d": collections_30.get("total_expected_amount", 0.0),
        "expected_collections_count": collections_30.get("invoice_count", 0),
        "overdue_amount": overdue.get("total_overdue_amount", 0.0),
        "overdue_count": overdue.get("overdue_count", 0),
        "day_zero": {
            "runs_out_in_window": day_zero.get("runs_out_in_window", False),
            "day_zero_date": day_zero.get("day_zero_date"),
            "min_balance": day_zero.get("min_balance", 0.0),
            "min_balance_date": day_zero.get("min_balance_date"),
        },
        "top_risky_customers": risky_customers.get("customers", []),
        "invoice_ageing": ageing_buckets,
        "total_open_receivables": total_open_receivables,
    }
