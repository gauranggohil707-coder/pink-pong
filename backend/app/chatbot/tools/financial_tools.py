"""Pure-Python, deterministic, read-only financial tools scoped by owner_id."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chatbot.tools.read_only import read_only_session
from app.database import repository
from app.database.models import Invoice, Prediction, Transaction
from app.services import prediction_service


def _parse_period_days(period: str | None, default: int = 30) -> int:
    if not period:
        return default
    text = str(period).strip().lower()
    if text.endswith("d") and text[:-1].isdigit():
        return max(1, min(365, int(text[:-1])))
    if text.isdigit():
        return max(1, min(365, int(text)))
    if "week" in text:
        return 7
    if "quarter" in text or "90" in text:
        return 90
    if "60" in text or "two month" in text or "2 month" in text:
        return 60
    return default


def _as_of_date(db: Session, owner_id: int) -> str:
    latest_tx = db.execute(
        select(Transaction.date)
        .where(Transaction.owner_id == owner_id)
        .order_by(Transaction.date.desc())
        .limit(1)
    ).scalar_one_or_none()
    if latest_tx:
        return str(latest_tx)
    latest_inv = db.execute(
        select(Invoice.invoice_date)
        .where(Invoice.owner_id == owner_id)
        .order_by(Invoice.invoice_date.desc())
        .limit(1)
    ).scalar_one_or_none()
    return str(latest_inv) if latest_inv else date.today().isoformat()


def get_cash_position(db: Session, owner_id: int) -> dict[str, Any]:
    """Return current cash balance, recent 30d inflows/outflows, and net cash change."""
    with read_only_session(db):
        tx_df = repository.get_transactions_df(db, owner_id=owner_id)

    if tx_df.empty:
        return {
            "tool_name": "get_cash_position",
            "data_source": "transactions",
            "as_of_date": date.today().isoformat(),
            "date_range": None,
            "data_quality": "missing",
            "note": "No transaction history uploaded yet. Upload a transactions CSV to view your cash position.",
            "current_balance": None,
        }

    tx_df = tx_df.sort_values("date").reset_index(drop=True)
    first_open = tx_df["opening_balance"].dropna()
    opening = float(first_open.iloc[0]) if not first_open.empty else 0.0
    total_in = float(tx_df["inflow"].sum())
    total_out = float(tx_df["outflow"].sum())
    current_balance = round(opening + total_in - total_out, 2)

    recent_30 = tx_df.tail(30)
    in_30 = round(float(recent_30["inflow"].sum()), 2)
    out_30 = round(float(recent_30["outflow"].sum()), 2)
    net_30 = round(in_30 - out_30, 2)

    prev_30 = tx_df.iloc[-60:-30] if len(tx_df) >= 60 else tx_df.iloc[0:0]
    prev_net_30 = (
        round(float(prev_30["inflow"].sum() - prev_30["outflow"].sum()), 2)
        if not prev_30.empty
        else None
    )

    as_of = str(tx_df["date"].iloc[-1])
    return {
        "tool_name": "get_cash_position",
        "data_source": "transactions",
        "as_of_date": as_of,
        "date_range": {"start": str(tx_df["date"].iloc[0]), "end": as_of},
        "data_quality": "complete",
        "note": None,
        "current_balance": current_balance,
        "opening_balance": round(opening, 2),
        "total_inflows_all_time": round(total_in, 2),
        "total_outflows_all_time": round(total_out, 2),
        "last_30d_inflows": in_30,
        "last_30d_outflows": out_30,
        "last_30d_net": net_30,
        "prior_30d_net": prev_net_30,
        "days_recorded": len(tx_df),
    }


def get_cashflow_forecast(
    db: Session, owner_id: int, days: int = 30
) -> dict[str, Any]:
    """Return cash-flow forecast from the existing forecasting pipeline."""
    horizon = max(1, min(90, int(days)))
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        data = repository.get_forecast(db, owner_id=owner_id, days=horizon)
        if data is not None and len(data["forecast"]) < horizon:
            tx_df = repository.get_transactions_df(db, owner_id=owner_id)
            scheduled = repository.get_scheduled_inflows(db, owner_id=owner_id)
            data = prediction_service.forecast_cashflow(
                tx_df,
                horizon_days=horizon,
                scheduled_inflows=scheduled or None,
                currency="INR",
            )

    if not data or not data.get("forecast"):
        return {
            "tool_name": "get_cashflow_forecast",
            "data_source": "forecast_points, alerts",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No cash-flow forecast exists yet. Upload invoices and transactions CSVs first.",
            "horizon_days": horizon,
            "forecast": [],
            "alerts": [],
        }

    pts = data["forecast"]
    min_pt = min(pts, key=lambda p: p["predicted_balance"])
    max_pt = max(pts, key=lambda p: p["predicted_balance"])
    end_pt = pts[-1]
    start_pt = pts[0]

    return {
        "tool_name": "get_cashflow_forecast",
        "data_source": "forecast_points, alerts, ml.predict",
        "as_of_date": as_of,
        "date_range": {"start": start_pt["date"], "end": end_pt["date"]},
        "data_quality": "complete",
        "note": None,
        "horizon_days": horizon,
        "starting_projected_balance": round(float(start_pt["predicted_balance"]), 2),
        "ending_balance": round(float(end_pt["predicted_balance"]), 2),
        "ending_lower": round(float(end_pt["lower"]), 2),
        "ending_upper": round(float(end_pt["upper"]), 2),
        "min_balance": round(float(min_pt["predicted_balance"]), 2),
        "min_balance_date": min_pt["date"],
        "max_balance": round(float(max_pt["predicted_balance"]), 2),
        "alerts": data.get("alerts", []),
        "forecast": pts,
    }


def get_risky_customers(
    db: Session, owner_id: int, limit: int = 10
) -> dict[str, Any]:
    """Rank customers by ML late-payment predictions and historical payment behavior."""
    top_n = max(1, min(50, int(limit)))
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        open_rows = db.execute(
            select(Invoice, Prediction)
            .join(Prediction, Invoice.id == Prediction.invoice_db_id)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
        ).all()
        closed_rows = db.execute(
            select(Invoice.customer_name, Invoice.due_date, Invoice.paid_date)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_not(None))
        ).all()

    if not open_rows:
        return {
            "tool_name": "get_risky_customers",
            "data_source": "invoices, predictions",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No unpaid invoices with risk predictions found.",
            "customers": [],
        }

    history_stats: dict[str, dict[str, int]] = defaultdict(lambda: {"paid": 0, "late": 0})
    for cust_name, due_str, paid_str in closed_rows:
        if paid_str and due_str:
            history_stats[cust_name]["paid"] += 1
            if str(paid_str) > str(due_str):
                history_stats[cust_name]["late"] += 1

    grouped: dict[str, dict[str, Any]] = {}
    for inv, pred in open_rows:
        entry = grouped.setdefault(
            inv.customer_name,
            {
                "customer": inv.customer_name,
                "open_invoices": 0,
                "open_amount": 0.0,
                "at_risk_amount": 0.0,
                "max_late_probability": 0.0,
                "probs": [],
                "expected_days_late": [],
                "suggestion": pred.suggestion,
            },
        )
        entry["open_invoices"] += 1
        entry["open_amount"] += float(inv.amount)
        if pred.late_probability > 0.5:
            entry["at_risk_amount"] += float(inv.amount)
        if pred.late_probability >= entry["max_late_probability"]:
            entry["max_late_probability"] = float(pred.late_probability)
            entry["suggestion"] = pred.suggestion
        entry["probs"].append(float(pred.late_probability))
        entry["expected_days_late"].append(int(pred.expected_days_late))

    ranked = []
    for item in grouped.values():
        hist = history_stats.get(item["customer"], {"paid": 0, "late": 0})
        hist_late_pct = (
            round((hist["late"] / hist["paid"]) * 100, 1) if hist["paid"] > 0 else None
        )
        ranked.append(
            {
                "customer": item["customer"],
                "open_invoices": item["open_invoices"],
                "open_amount": round(item["open_amount"], 2),
                "at_risk_amount": round(item["at_risk_amount"], 2),
                "max_late_probability": round(item["max_late_probability"], 2),
                "avg_late_probability": round(sum(item["probs"]) / len(item["probs"]), 2),
                "avg_expected_days_late": round(
                    sum(item["expected_days_late"]) / len(item["expected_days_late"]), 1
                ),
                "historical_paid_count": hist["paid"],
                "historical_late_pct": hist_late_pct,
                "suggestion": item["suggestion"],
            }
        )

    ranked.sort(
        key=lambda x: (x["max_late_probability"], x["at_risk_amount"], x["open_amount"]),
        reverse=True,
    )

    return {
        "tool_name": "get_risky_customers",
        "data_source": "invoices, predictions",
        "as_of_date": as_of,
        "date_range": None,
        "data_quality": "complete",
        "note": None,
        "total_open_customers": len(ranked),
        "customers": ranked[:top_n],
    }


def get_overdue_invoices(db: Session, owner_id: int) -> dict[str, Any]:
    """Return overdue open invoices, days overdue, aging buckets, and totals."""
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        as_of_dt = datetime.strptime(as_of[:10], "%Y-%m-%d").date()
        open_invoices = db.execute(
            select(Invoice, Prediction)
            .outerjoin(Prediction, Invoice.id == Prediction.invoice_db_id)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
            .order_by(Invoice.due_date.asc())
        ).all()

    if not open_invoices:
        return {
            "tool_name": "get_overdue_invoices",
            "data_source": "invoices",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No open invoices found.",
            "overdue_count": 0,
            "total_overdue_amount": 0.0,
            "aging_buckets": {},
            "invoices": [],
        }

    buckets: dict[str, dict[str, Any]] = {
        "1-15": {"count": 0, "amount": 0.0},
        "16-30": {"count": 0, "amount": 0.0},
        "31-45": {"count": 0, "amount": 0.0},
        "46-60": {"count": 0, "amount": 0.0},
        "60+": {"count": 0, "amount": 0.0},
    }
    overdue_items: list[dict[str, Any]] = []
    total_overdue = 0.0

    for inv, pred in open_invoices:
        due_dt = datetime.strptime(inv.due_date[:10], "%Y-%m-%d").date()
        days_overdue = (as_of_dt - due_dt).days
        if days_overdue <= 0:
            continue

        total_overdue += float(inv.amount)
        if days_overdue <= 15:
            bucket = "1-15"
        elif days_overdue <= 30:
            bucket = "16-30"
        elif days_overdue <= 45:
            bucket = "31-45"
        elif days_overdue <= 60:
            bucket = "46-60"
        else:
            bucket = "60+"

        buckets[bucket]["count"] += 1
        buckets[bucket]["amount"] = round(buckets[bucket]["amount"] + float(inv.amount), 2)

        overdue_items.append(
            {
                "invoice_id": inv.invoice_id,
                "customer": inv.customer_name,
                "amount": round(float(inv.amount), 2),
                "due_date": inv.due_date,
                "days_overdue": days_overdue,
                "aging_bucket": bucket,
                "late_probability": round(float(pred.late_probability), 2) if pred else None,
                "expected_pay_date": pred.expected_pay_date if pred else inv.due_date,
            }
        )

    overdue_items.sort(key=lambda x: (x["days_overdue"], x["amount"]), reverse=True)
    return {
        "tool_name": "get_overdue_invoices",
        "data_source": "invoices, predictions",
        "as_of_date": as_of,
        "date_range": {"start": overdue_items[-1]["due_date"] if overdue_items else as_of, "end": as_of},
        "data_quality": "complete",
        "note": None,
        "overdue_count": len(overdue_items),
        "total_overdue_amount": round(total_overdue, 2),
        "aging_buckets": buckets,
        "invoices": overdue_items[:20],
    }


def get_outstanding_invoices(db: Session, owner_id: int) -> dict[str, Any]:
    """Return open invoices count, total amount, and highest-value items."""
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        rows = db.execute(
            select(Invoice, Prediction)
            .outerjoin(Prediction, Invoice.id == Prediction.invoice_db_id)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
            .order_by(Invoice.amount.desc())
        ).all()

    if not rows:
        return {
            "tool_name": "get_outstanding_invoices",
            "data_source": "invoices",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No open invoices found.",
            "open_count": 0,
            "total_open_amount": 0.0,
            "invoices": [],
        }

    total_open = round(sum(float(inv.amount) for inv, _ in rows), 2)
    at_risk = [
        (inv, pred) for inv, pred in rows if pred is not None and pred.late_probability > 0.5
    ]
    top_items = [
        {
            "invoice_id": inv.invoice_id,
            "customer": inv.customer_name,
            "amount": round(float(inv.amount), 2),
            "due_date": inv.due_date,
            "late_probability": round(float(pred.late_probability), 2) if pred else None,
            "expected_pay_date": pred.expected_pay_date if pred else inv.due_date,
        }
        for inv, pred in rows[:15]
    ]

    return {
        "tool_name": "get_outstanding_invoices",
        "data_source": "invoices, predictions",
        "as_of_date": as_of,
        "date_range": None,
        "data_quality": "complete",
        "note": None,
        "open_count": len(rows),
        "total_open_amount": total_open,
        "at_risk_count": len(at_risk),
        "at_risk_amount": round(sum(float(inv.amount) for inv, _ in at_risk), 2),
        "invoices": top_items,
    }


def get_expected_collections(
    db: Session, owner_id: int, days: int = 30
) -> dict[str, Any]:
    """Compute expected collections from unpaid invoices using ML predicted payment dates."""
    horizon = max(1, min(90, int(days)))
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        as_of_dt = datetime.strptime(as_of[:10], "%Y-%m-%d").date()
        end_dt = as_of_dt + timedelta(days=horizon)
        rows = db.execute(
            select(Invoice, Prediction)
            .join(Prediction, Invoice.id == Prediction.invoice_db_id)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
        ).all()

    if not rows:
        return {
            "tool_name": "get_expected_collections",
            "data_source": "invoices, predictions",
            "as_of_date": as_of,
            "date_range": {"start": as_of, "end": (datetime.strptime(as_of[:10], "%Y-%m-%d").date() + timedelta(days=horizon)).isoformat()},
            "data_quality": "missing",
            "note": "No unpaid invoices or ML collection predictions found.",
            "horizon_days": horizon,
            "total_expected_amount": 0.0,
            "invoice_count": 0,
            "weekly_breakdown": [],
        }

    weekly: dict[str, float] = defaultdict(float)
    total_window = 0.0
    count_window = 0
    overdue_predicted_amount = 0.0
    overdue_predicted_count = 0

    for inv, pred in rows:
        pay_dt = datetime.strptime(pred.expected_pay_date[:10], "%Y-%m-%d").date()
        amt = float(inv.amount)
        if pay_dt < as_of_dt:
            overdue_predicted_amount += amt
            overdue_predicted_count += 1
        elif pay_dt <= end_dt:
            total_window += amt
            count_window += 1
            week_idx = max(1, ((pay_dt - as_of_dt).days // 7) + 1)
            weekly[f"Week {week_idx}"] += amt

    weekly_list = [
        {"period": label, "amount": round(val, 2)}
        for label, val in sorted(weekly.items(), key=lambda x: int(x[0].split()[1]))
    ]

    return {
        "tool_name": "get_expected_collections",
        "data_source": "invoices, predictions",
        "as_of_date": as_of,
        "date_range": {"start": as_of, "end": end_dt.isoformat()},
        "data_quality": "complete",
        "note": None,
        "horizon_days": horizon,
        "total_expected_amount": round(total_window, 2),
        "invoice_count": count_window,
        "overdue_predicted_amount": round(overdue_predicted_amount, 2),
        "overdue_predicted_count": overdue_predicted_count,
        "weekly_breakdown": weekly_list,
    }


def get_expense_breakdown(
    db: Session, owner_id: int, period: str = "30d"
) -> dict[str, Any]:
    """Summarize cash outflows by period from transactions (honest partial note on missing categories)."""
    days = _parse_period_days(period, default=30)
    with read_only_session(db):
        tx_df = repository.get_transactions_df(db, owner_id=owner_id)

    if tx_df.empty:
        return {
            "tool_name": "get_expense_breakdown",
            "data_source": "transactions",
            "as_of_date": date.today().isoformat(),
            "date_range": None,
            "data_quality": "missing",
            "note": "No transaction data uploaded yet. No expense or outflow records exist.",
            "total_outflows": 0.0,
        }

    tx_df = tx_df.sort_values("date").reset_index(drop=True)
    recent = tx_df.tail(days)
    prev = tx_df.iloc[-(days * 2) : -days] if len(tx_df) >= days * 2 else tx_df.iloc[0:0]

    total_out = round(float(recent["outflow"].sum()), 2)
    avg_daily_out = round(float(recent["outflow"].mean()), 2)
    prev_out = round(float(prev["outflow"].sum()), 2) if not prev.empty else None
    change_pct = (
        round(((total_out - prev_out) / prev_out) * 100, 1)
        if prev_out and prev_out > 0
        else None
    )

    top_days_df = recent.sort_values("outflow", ascending=False).head(5)
    top_outflow_days = [
        {"date": str(r["date"]), "outflow": round(float(r["outflow"]), 2)}
        for _, r in top_days_df.iterrows()
    ]

    # Group into weekly bars for charting
    weekly_bars = []
    for idx in range(0, len(recent), 7):
        chunk = recent.iloc[idx : idx + 7]
        weekly_bars.append(
            {
                "label": f"{chunk['date'].iloc[0][5:]}",
                "outflow": round(float(chunk["outflow"].sum()), 2),
                "inflow": round(float(chunk["inflow"].sum()), 2),
            }
        )

    return {
        "tool_name": "get_expense_breakdown",
        "data_source": "transactions",
        "as_of_date": str(recent["date"].iloc[-1]),
        "date_range": {"start": str(recent["date"].iloc[0]), "end": str(recent["date"].iloc[-1])},
        "data_quality": "partial",
        "note": (
            "Transactions store aggregate daily cash outflows only; expense categories "
            "(such as payroll, rent, or vendors) are not present in the uploaded data."
        ),
        "period_days": len(recent),
        "total_outflows": total_out,
        "avg_daily_outflow": avg_daily_out,
        "previous_period_outflows": prev_out,
        "change_vs_previous_pct": change_pct,
        "top_outflow_days": top_outflow_days,
        "weekly_outflows": weekly_bars,
    }


def explain_cashflow_change(
    db: Session, owner_id: int, period: str = "30d"
) -> dict[str, Any]:
    """Identify numeric drivers of cash-flow improvement or decline between periods."""
    days = _parse_period_days(period, default=30)
    with read_only_session(db):
        tx_df = repository.get_transactions_df(db, owner_id=owner_id)

    if tx_df.empty:
        return {
            "tool_name": "explain_cashflow_change",
            "data_source": "transactions",
            "as_of_date": date.today().isoformat(),
            "date_range": None,
            "data_quality": "missing",
            "note": "No transaction history uploaded yet.",
        }

    tx_df = tx_df.sort_values("date").reset_index(drop=True)
    recent = tx_df.tail(days)
    prev = tx_df.iloc[-(days * 2) : -days] if len(tx_df) >= days * 2 else tx_df.iloc[0:0]

    curr_in = round(float(recent["inflow"].sum()), 2)
    curr_out = round(float(recent["outflow"].sum()), 2)
    curr_net = round(curr_in - curr_out, 2)

    overdue = get_overdue_invoices(db, owner_id)
    risky = get_risky_customers(db, owner_id, limit=3)

    if prev.empty:
        return {
            "tool_name": "explain_cashflow_change",
            "data_source": "transactions, invoices, predictions",
            "as_of_date": str(recent["date"].iloc[-1]),
            "date_range": {"start": str(recent["date"].iloc[0]), "end": str(recent["date"].iloc[-1])},
            "data_quality": "partial",
            "note": f"Fewer than {days * 2} days of transactions exist, so prior-period comparison is unavailable.",
            "current_inflows": curr_in,
            "current_outflows": curr_out,
            "current_net": curr_net,
            "overdue_total": overdue.get("total_overdue_amount", 0.0),
            "overdue_count": overdue.get("overdue_count", 0),
            "top_risky_customers": risky.get("customers", [])[:3],
        }

    prev_in = round(float(prev["inflow"].sum()), 2)
    prev_out = round(float(prev["outflow"].sum()), 2)
    prev_net = round(prev_in - prev_out, 2)

    inflow_delta = round(curr_in - prev_in, 2)
    outflow_delta = round(curr_out - prev_out, 2)
    net_delta = round(curr_net - prev_net, 2)

    direction = "declining" if net_delta < 0 else "improving"
    return {
        "tool_name": "explain_cashflow_change",
        "data_source": "transactions, invoices, predictions",
        "as_of_date": str(recent["date"].iloc[-1]),
        "date_range": {"start": str(prev["date"].iloc[0]), "end": str(recent["date"].iloc[-1])},
        "data_quality": "complete",
        "note": None,
        "period_days": days,
        "direction": direction,
        "current_inflows": curr_in,
        "previous_inflows": prev_in,
        "inflow_delta": inflow_delta,
        "current_outflows": curr_out,
        "previous_outflows": prev_out,
        "outflow_delta": outflow_delta,
        "current_net": curr_net,
        "previous_net": prev_net,
        "net_delta": net_delta,
        "overdue_total": overdue.get("total_overdue_amount", 0.0),
        "overdue_count": overdue.get("overdue_count", 0),
        "top_risky_customers": risky.get("customers", [])[:3],
    }


def get_financial_alerts(db: Session, owner_id: int) -> dict[str, Any]:
    """Return stored shortfall/critical alerts plus deterministic risk flags."""
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        stored_alerts = repository.get_alerts(db, owner_id=owner_id)
        has_any = repository.has_data(db, owner_id=owner_id)

    if not has_any:
        return {
            "tool_name": "get_financial_alerts",
            "data_source": "alerts, invoices, predictions",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No financial data uploaded yet.",
            "alerts": [],
            "risk_flags": [],
        }

    outstanding = get_outstanding_invoices(db, owner_id)
    overdue = get_overdue_invoices(db, owner_id)
    day_zero = get_day_zero_date(db, owner_id)

    risk_flags: list[dict[str, Any]] = []
    if overdue["overdue_count"] > 0:
        risk_flags.append(
            {
                "severity": "warning",
                "title": f"{overdue['overdue_count']} overdue invoices",
                "amount": overdue["total_overdue_amount"],
            }
        )
    if outstanding.get("at_risk_count", 0) > 0:
        risk_flags.append(
            {
                "severity": "warning",
                "title": f"{outstanding['at_risk_count']} high-risk unpaid invoices (>50% late risk)",
                "amount": outstanding["at_risk_amount"],
            }
        )
    if day_zero.get("runs_out_in_window"):
        risk_flags.append(
            {
                "severity": "critical",
                "title": f"Cash projected to run out on {day_zero['day_zero_date']}",
                "amount": 0.0,
            }
        )

    return {
        "tool_name": "get_financial_alerts",
        "data_source": "alerts, invoices, predictions, forecast_points",
        "as_of_date": as_of,
        "date_range": None,
        "data_quality": "complete",
        "note": None,
        "alerts": stored_alerts,
        "risk_flags": risk_flags,
        "overdue_count": overdue["overdue_count"],
        "overdue_amount": overdue["total_overdue_amount"],
        "at_risk_count": outstanding.get("at_risk_count", 0),
        "at_risk_amount": outstanding.get("at_risk_amount", 0.0),
    }


def get_day_zero_date(
    db: Session, owner_id: int, horizon_days: int = 90
) -> dict[str, Any]:
    """Phase C: Compute exact Day Zero date when predicted balance hits <= 0, if any."""
    fc = get_cashflow_forecast(db, owner_id, days=horizon_days)
    if fc["data_quality"] == "missing":
        return {
            "tool_name": "get_day_zero_date",
            "data_source": "forecast_points",
            "as_of_date": fc["as_of_date"],
            "date_range": None,
            "data_quality": "missing",
            "note": fc["note"],
            "runs_out_in_window": False,
            "day_zero_date": None,
        }

    pts = fc["forecast"]
    zero_pt = next((pt for pt in pts if float(pt["predicted_balance"]) <= 0.0), None)
    if zero_pt is not None:
        as_of_dt = datetime.strptime(fc["as_of_date"][:10], "%Y-%m-%d").date()
        zero_dt = datetime.strptime(zero_pt["date"][:10], "%Y-%m-%d").date()
        days_until = max(0, (zero_dt - as_of_dt).days)
        return {
            "tool_name": "get_day_zero_date",
            "data_source": "forecast_points",
            "as_of_date": fc["as_of_date"],
            "date_range": fc["date_range"],
            "data_quality": "complete",
            "note": None,
            "runs_out_in_window": True,
            "day_zero_date": zero_pt["date"],
            "days_until_zero": days_until,
            "balance_on_day_zero": round(float(zero_pt["predicted_balance"]), 2),
            "min_balance": fc["min_balance"],
            "min_balance_date": fc["min_balance_date"],
        }

    return {
        "tool_name": "get_day_zero_date",
        "data_source": "forecast_points",
        "as_of_date": fc["as_of_date"],
        "date_range": fc["date_range"],
        "data_quality": "complete",
        "note": f"Cash never runs out within the {len(pts)}-day forecast window.",
        "runs_out_in_window": False,
        "day_zero_date": None,
        "horizon_days": len(pts),
        "min_balance": fc["min_balance"],
        "min_balance_date": fc["min_balance_date"],
        "ending_balance": fc["ending_balance"],
    }


def get_reminder_draft_data(
    db: Session,
    owner_id: int,
    customer_name: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Phase C: Gather exact invoice details for payment reminder drafts (no emails sent)."""
    top_n = max(1, min(10, int(limit)))
    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        stmt = (
            select(Invoice, Prediction)
            .join(Prediction, Invoice.id == Prediction.invoice_db_id)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
            .order_by(Prediction.late_probability.desc(), Invoice.amount.desc())
        )
        rows = db.execute(stmt).all()

    if not rows:
        return {
            "tool_name": "get_reminder_draft_data",
            "data_source": "invoices, predictions",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No unpaid invoices found to draft reminders for.",
            "drafts": [],
        }

    if customer_name:
        needle = customer_name.strip().lower()
        filtered = [(inv, pred) for inv, pred in rows if needle in inv.customer_name.lower()]
    else:
        filtered = [(inv, pred) for inv, pred in rows if pred.late_probability >= 0.5] or rows

    by_customer: dict[str, dict[str, Any]] = {}
    for inv, pred in filtered:
        entry = by_customer.setdefault(
            inv.customer_name,
            {
                "customer": inv.customer_name,
                "total_amount": 0.0,
                "max_late_probability": 0.0,
                "invoices": [],
            },
        )
        entry["total_amount"] = round(entry["total_amount"] + float(inv.amount), 2)
        entry["max_late_probability"] = max(
            entry["max_late_probability"], float(pred.late_probability)
        )
        if len(entry["invoices"]) < 5:
            entry["invoices"].append(
                {
                    "invoice_id": inv.invoice_id,
                    "amount": round(float(inv.amount), 2),
                    "due_date": inv.due_date,
                    "expected_pay_date": pred.expected_pay_date,
                    "late_probability": round(float(pred.late_probability), 2),
                }
            )

    draft_targets = sorted(
        by_customer.values(),
        key=lambda x: (x["max_late_probability"], x["total_amount"]),
        reverse=True,
    )[:top_n]

    return {
        "tool_name": "get_reminder_draft_data",
        "data_source": "invoices, predictions",
        "as_of_date": as_of,
        "date_range": None,
        "data_quality": "complete",
        "note": None,
        "drafts": draft_targets,
    }
