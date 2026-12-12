"""Database repository layer; routes interact with SQLite exclusively through this module."""

from datetime import datetime, timezone
import pandas as pd
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.database.models import (
    AlertModel,
    ForecastPointModel,
    Invoice,
    Prediction,
    Transaction,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def save_invoices(db: Session, df: pd.DataFrame) -> int:
    """Replace stored invoices with validated records from the uploaded DataFrame."""
    db.execute(delete(Prediction))
    db.execute(delete(Invoice))

    now = _utc_now_iso()
    deduped = df.drop_duplicates(subset=["invoice_id"], keep="first")
    records = [
        {
            "invoice_id": str(row["invoice_id"]),
            "customer_id": str(row["customer_id"]),
            "customer_name": str(row["customer_name"]),
            "invoice_date": str(row["invoice_date"]),
            "due_date": str(row["due_date"]),
            "paid_date": (
                None
                if row.get("paid_date") is None
                or pd.isna(row.get("paid_date"))
                or str(row.get("paid_date")).strip() == ""
                else str(row.get("paid_date")).strip()
            ),
            "amount": float(row["amount"]),
            "currency": str(row.get("currency") or "INR"),
            "payment_terms_days": int(row["payment_terms_days"]),
            "type": str(row["type"]),
            "uploaded_at": now,
        }
        for row in deduped.to_dict(orient="records")
    ]
    if records:
        db.execute(insert(Invoice), records)
    db.commit()
    return len(records)


def save_transactions(db: Session, df: pd.DataFrame) -> int:
    """Replace stored daily transactions with validated records."""
    db.execute(delete(Transaction))

    deduped = df.drop_duplicates(subset=["date"], keep="first")
    records = [
        {
            "date": str(row["date"]),
            "inflow": float(row["inflow"]),
            "outflow": float(row["outflow"]),
            "opening_balance": (
                None
                if row.get("opening_balance") is None or pd.isna(row.get("opening_balance"))
                else float(row["opening_balance"])
            ),
        }
        for row in deduped.to_dict(orient="records")
    ]
    if records:
        db.execute(insert(Transaction), records)
    db.commit()
    return len(records)


def replace_predictions(db: Session, predictions: list[dict]) -> None:
    """Replace all invoice risk predictions."""
    db.execute(delete(Prediction))
    now = _utc_now_iso()
    records = [
        {
            "invoice_id": str(item["invoice_id"]),
            "late_probability": float(item["late_probability"]),
            "expected_days_late": int(item["expected_days_late"]),
            "expected_pay_date": str(item["expected_pay_date"]),
            "suggestion": str(item["suggestion"]),
            "computed_at": now,
        }
        for item in predictions
    ]
    if records:
        db.execute(insert(Prediction), records)
    db.commit()


def replace_forecast(db: Session, forecast_data: dict) -> None:
    """Replace forecast points and cash-flow alerts."""
    db.execute(delete(ForecastPointModel))
    db.execute(delete(AlertModel))

    now = _utc_now_iso()
    points = [
        ForecastPointModel(
            date=str(pt["date"]),
            predicted_balance=float(pt["predicted_balance"]),
            lower=float(pt["lower"]),
            upper=float(pt["upper"]),
            computed_at=now,
        )
        for pt in forecast_data.get("forecast", [])
    ]
    alerts = [
        AlertModel(
            type=str(al["type"]),
            date=str(al["date"]),
            message=str(al["message"]),
            created_at=now,
        )
        for al in forecast_data.get("alerts", [])
    ]
    db.add_all(points)
    db.add_all(alerts)
    db.commit()


def get_invoices_risk(db: Session, limit: int = 50, sort_by_risk: bool = True) -> list[dict]:
    """Return unpaid invoices joined with their late-payment predictions."""
    stmt = (
        select(Invoice, Prediction)
        .join(Prediction, Invoice.invoice_id == Prediction.invoice_id)
        .where(Invoice.paid_date.is_(None))
    )
    if sort_by_risk:
        stmt = stmt.order_by(Prediction.late_probability.desc(), Invoice.due_date.asc())
    else:
        stmt = stmt.order_by(Invoice.due_date.asc(), Invoice.invoice_id.asc())

    stmt = stmt.limit(limit)
    rows = db.execute(stmt).all()
    return [
        {
            "invoice_id": inv.invoice_id,
            "customer": inv.customer_name,
            "amount": inv.amount,
            "currency": inv.currency,
            "late_probability": pred.late_probability,
            "expected_pay_date": pred.expected_pay_date,
            "suggestion": pred.suggestion,
        }
        for inv, pred in rows
    ]


def get_forecast(db: Session, days: int = 30) -> dict | None:
    """Return forecast points within the requested horizon and corresponding alerts."""
    points = (
        db.execute(
            select(ForecastPointModel)
            .order_by(ForecastPointModel.date.asc())
            .limit(days)
        )
        .scalars()
        .all()
    )
    if not points:
        return None

    end_date = points[-1].date
    alerts = (
        db.execute(
            select(AlertModel)
            .where(AlertModel.date <= end_date)
            .order_by(AlertModel.date.asc())
        )
        .scalars()
        .all()
    )

    return {
        "horizon_days": days,
        "forecast": [
            {
                "date": pt.date,
                "predicted_balance": pt.predicted_balance,
                "lower": pt.lower,
                "upper": pt.upper,
            }
            for pt in points
        ],
        "alerts": [
            {
                "type": al.type,
                "date": al.date,
                "message": al.message,
            }
            for al in alerts
        ],
    }


def get_alerts(db: Session) -> list[dict]:
    """Return all stored cash-flow alerts."""
    alerts = db.execute(select(AlertModel).order_by(AlertModel.date.asc())).scalars().all()
    return [
        {
            "type": al.type,
            "date": al.date,
            "message": al.message,
        }
        for al in alerts
    ]


def get_transactions_df(db: Session) -> pd.DataFrame:
    """Load stored daily transactions as a DataFrame ordered by date."""
    rows = db.execute(select(Transaction).order_by(Transaction.date.asc())).scalars().all()
    if not rows:
        return pd.DataFrame(columns=["date", "inflow", "outflow", "opening_balance"])
    return pd.DataFrame(
        [
            {
                "date": r.date,
                "inflow": r.inflow,
                "outflow": r.outflow,
                "opening_balance": r.opening_balance,
            }
            for r in rows
        ]
    )


def get_scheduled_inflows(db: Session) -> dict[str, float]:
    """Aggregate expected AR collection inflows by predicted pay date for unpaid invoices."""
    stmt = (
        select(Prediction.expected_pay_date, Invoice.amount)
        .join(Invoice, Invoice.invoice_id == Prediction.invoice_id)
        .where(Invoice.paid_date.is_(None))
    )
    inflows: dict[str, float] = {}
    for pay_date, amount in db.execute(stmt).all():
        key = str(pay_date)
        inflows[key] = inflows.get(key, 0.0) + float(amount)
    return inflows


def has_data(db: Session) -> bool:
    """Check whether invoices and forecast points exist in the database."""
    has_inv = db.execute(select(Invoice.invoice_id).limit(1)).first() is not None
    has_fc = db.execute(select(ForecastPointModel.id).limit(1)).first() is not None
    return has_inv and has_fc
