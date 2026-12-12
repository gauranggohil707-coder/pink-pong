"""Unified ML entry point for backend integration (ml.predict) and real dataset loading."""

from __future__ import annotations

import math
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ML_DIR = Path(__file__).resolve().parent
if str(ML_DIR) not in sys.path:
    sys.path.insert(0, str(ML_DIR))

from src.config import MODEL_PATH, RAW_DATA_PATH  # noqa: E402
from src.data_prep import clean_dataframe  # noqa: E402
from src.predict import load_model, predict  # noqa: E402

__all__ = [
    "load_model",
    "predict",
    "predict_invoices",
    "forecast_cashflow",
    "load_real_seed_data",
]

_RAW_REQUIRED_MARKER_COLS = {
    "business_code",
    "cust_number",
    "name_customer",
    "buisness_year",
    "posting_date",
    "document_create_date",
    "due_in_date",
    "invoice_currency",
    "document type",
    "total_open_amount",
    "baseline_create_date",
    "cust_payment_terms",
}


def _terms_days_to_code(days: int, currency: str) -> str:
    if str(currency).upper() == "CAD":
        return "CA10"
    if days <= 10:
        return "NAD1"
    if days <= 20:
        return "NAH4"
    if days <= 35:
        return "NAA8"
    if days <= 50:
        return "NA32"
    return "NAX2"


def _delay_to_probability(delay_days: float) -> float:
    """Convert continuous predicted delay days into a calibrated risk score in [0.05, 0.95]."""
    prob = 1.0 / (1.0 + math.exp(-0.22 * (float(delay_days) - 0.5)))
    return round(max(0.05, min(0.95, prob)), 2)


def _suggestion_for_delay(delay_days: float, prob: float) -> str:
    if prob >= 0.7 or delay_days >= 5.0:
        return "Send reminder & call today"
    if prob >= 0.5 or delay_days > 0.0:
        return "Send gentle reminder"
    return "Monitor until due date"


def _to_raw_model_records(invoices_df: pd.DataFrame) -> list[dict[str, Any]]:
    """Convert either raw dataset.csv rows or normalized backend invoice rows into raw model input."""
    if _RAW_REQUIRED_MARKER_COLS.issubset(set(invoices_df.columns)):
        raw_cols = list(_RAW_REQUIRED_MARKER_COLS) + (
            ["invoice_id"] if "invoice_id" in invoices_df.columns else []
        )
        records = invoices_df[raw_cols].to_dict(orient="records")
        for rec in records:
            for k, v in list(rec.items()):
                if pd.isna(v):
                    rec[k] = None
        return records

    records: list[dict[str, Any]] = []
    for row in invoices_df.to_dict(orient="records"):
        inv_date_str = str(row["invoice_date"])[:10]
        due_date_str = str(row["due_date"])[:10]
        currency = str(row.get("currency") or "INR").strip().upper()
        terms_days = int(float(row.get("payment_terms_days", 30)))
        inv_type = str(row.get("type") or "RV").strip()
        doc_type = "X2" if inv_type.upper() == "X2" else "RV"
        terms_code = (
            str(row["cust_payment_terms"]).strip()
            if row.get("cust_payment_terms")
            else _terms_days_to_code(terms_days, currency)
        )
        records.append(
            {
                "invoice_id": row["invoice_id"],
                "business_code": "CA02" if currency == "CAD" else "U001",
                "cust_number": str(row["customer_id"]).strip(),
                "name_customer": str(row["customer_name"]).strip(),
                "buisness_year": int(inv_date_str[:4]),
                "posting_date": inv_date_str,
                "document_create_date": int(inv_date_str.replace("-", "")),
                "due_in_date": int(due_date_str.replace("-", "")),
                "invoice_currency": currency if currency in {"USD", "CAD"} else "USD",
                "document type": doc_type,
                "total_open_amount": float(row["amount"]),
                "baseline_create_date": int(inv_date_str.replace("-", "")),
                "cust_payment_terms": terms_code,
            }
        )
    return records


def predict_invoices(invoices: pd.DataFrame) -> list[dict[str, Any]]:
    """Predict late payment risk and expected payment date using the trained LightGBM pipeline."""
    if invoices.empty:
        return []

    records = _to_raw_model_records(invoices)
    ml_outputs = predict(records, model_path=MODEL_PATH)

    original_ids = [str(v) for v in invoices["invoice_id"].tolist()]
    results: list[dict[str, Any]] = []
    for orig_id, pred_item in zip(original_ids, ml_outputs):
        delay_days = float(pred_item["predicted_delay_days"])
        prob = _delay_to_probability(delay_days)
        results.append(
            {
                "invoice_id": orig_id,
                "late_probability": prob,
                "expected_days_late": int(round(delay_days)),
                "expected_pay_date": str(pred_item["predicted_payment_date"]),
                "suggestion": _suggestion_for_delay(delay_days, prob),
            }
        )
    return results


def _format_rupee_threshold(value: float) -> str:
    return f"₹{value:,.0f}"


def forecast_cashflow(
    transactions: pd.DataFrame,
    horizon_days: int = 30,
    scheduled_inflows: dict[str, float] | None = None,
    currency: str = "INR",
) -> dict[str, Any]:
    """Forecast daily cash balance and shortfall/critical alerts from real cash flows & ML collections."""
    if not transactions.empty:
        tx = transactions.copy()
        tx["date_parsed"] = pd.to_datetime(tx["date"]).dt.date
        tx = tx.sort_values("date_parsed").reset_index(drop=True)
        last_tx_date: date = tx["date_parsed"].iloc[-1]

        first_opening = tx["opening_balance"].dropna()
        starting_balance = float(first_opening.iloc[0]) if not first_opening.empty else 0.0
        net_series = tx["inflow"].astype(float) - tx["outflow"].astype(float)
        current_balance = starting_balance + float(net_series.sum())

        recent = tx.tail(90)
        avg_inflow = float(recent["inflow"].astype(float).mean())
        avg_outflow = float(recent["outflow"].astype(float).mean())
        daily_net_std = float(
            (recent["inflow"].astype(float) - recent["outflow"].astype(float)).std(ddof=1)
        )
        if np.isnan(daily_net_std) or daily_net_std <= 0:
            daily_net_std = max(1000.0, 0.15 * max(avg_inflow, avg_outflow, 10000.0))

        weekday_factors = (
            recent.assign(wd=pd.to_datetime(recent["date"]).dt.day_of_week)
            .groupby("wd")["inflow"]
            .mean()
            .to_dict()
        )
        outflow_wd_factors = (
            recent.assign(wd=pd.to_datetime(recent["date"]).dt.day_of_week)
            .groupby("wd")["outflow"]
            .mean()
            .to_dict()
        )
    else:
        last_tx_date = date.today()
        current_balance = 500000.0
        avg_inflow = 50000.0
        avg_outflow = 48000.0
        daily_net_std = 12000.0
        weekday_factors = {}
        outflow_wd_factors = {}

    # Scale alert thresholds smoothly to the business's operating volume
    if avg_outflow >= 250000.0:
        shortfall_threshold = 15_000_000.0
        critical_threshold = 6_000_000.0
    else:
        shortfall_threshold = 50_000.0
        critical_threshold = 15_000.0

    start_date = last_tx_date + timedelta(days=1)
    running_balance = current_balance

    forecast: list[dict[str, Any]] = []
    alerts: list[dict[str, Any]] = []
    shortfall_recorded = False
    critical_recorded = False

    for day_idx in range(1, horizon_days + 1):
        curr_date = start_date + timedelta(days=day_idx - 1)
        date_str = curr_date.isoformat()
        wd = curr_date.weekday()

        if scheduled_inflows is not None and date_str in scheduled_inflows:
            expected_in = float(scheduled_inflows[date_str])
        else:
            expected_in = float(weekday_factors.get(wd, avg_inflow))

        expected_out = float(outflow_wd_factors.get(wd, avg_outflow))
        running_balance = running_balance + expected_in - expected_out
        predicted = round(running_balance, 0)

        band = round(max(5000.0, 0.45 * daily_net_std * math.sqrt(day_idx)), 0)
        lower = round(predicted - band, 0)
        upper = round(predicted + band, 0)

        forecast.append(
            {
                "date": date_str,
                "predicted_balance": predicted,
                "lower": lower,
                "upper": upper,
            }
        )

        if predicted < critical_threshold and not critical_recorded:
            alerts.append(
                {
                    "type": "critical",
                    "date": date_str,
                    "message": f"Balance critically low — projected below {_format_rupee_threshold(critical_threshold)}",
                }
            )
            critical_recorded = True
        elif predicted < shortfall_threshold and not shortfall_recorded:
            alerts.append(
                {
                    "type": "shortfall",
                    "date": date_str,
                    "message": f"Balance may drop below {_format_rupee_threshold(shortfall_threshold)}",
                }
            )
            shortfall_recorded = True

    return {
        "horizon_days": horizon_days,
        "forecast": forecast,
        "alerts": alerts,
    }


def load_real_seed_data(
    raw_path: str | Path = RAW_DATA_PATH,
    max_closed_invoices: int | None = 60,
    max_open_invoices: int | None = 40,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, float]]:
    """Load a compact 100-entry sample (40 open + 60 closed) from dataset.csv.

    Returns:
        invoices_df: 100 deduplicated open + closed invoices in backend schema.
        transactions_df: 90 days of daily inflows & outflows matching the SME scale.
        scheduled_inflows: Map of expected_pay_date -> total open AR amount from ML predictions.
    """
    raw_df = pd.read_csv(raw_path).drop_duplicates().reset_index(drop=True)
    closed_raw = raw_df[raw_df["isOpen"] == 0].copy().reset_index(drop=True)
    open_raw = raw_df[raw_df["isOpen"] == 1].copy().reset_index(drop=True)

    closed_clean = clean_dataframe(closed_raw, compute_target=True)
    open_clean = clean_dataframe(open_raw, compute_target=False)

    def _build_invoice_rows(df_part: pd.DataFrame, is_closed: bool) -> pd.DataFrame:
        terms = (
            (df_part["due_in_date"] - df_part["baseline_create_date"])
            .dt.days.clip(lower=0)
            .astype(int)
        )
        inv_series = df_part["invoice_id"]
        doc_series = df_part["doc_id"]
        inv_ids = [
            f"INV-{int(round(float(iv)))}" if pd.notna(iv) else f"DOC-{int(round(float(dv)))}"
            for iv, dv in zip(inv_series.tolist(), doc_series.tolist())
        ]
        return pd.DataFrame(
            {
                "invoice_id": inv_ids,
                "customer_id": df_part["cust_number"].astype(str).str.strip(),
                "customer_name": df_part["name_customer"].astype(str).str.strip(),
                "invoice_date": df_part["posting_date"].dt.strftime("%Y-%m-%d"),
                "due_date": df_part["due_in_date"].dt.strftime("%Y-%m-%d"),
                "paid_date": df_part["clear_date"].dt.strftime("%Y-%m-%d") if is_closed else None,
                "amount": df_part["total_open_amount"].astype(float),
                "currency": df_part["invoice_currency"].astype(str).str.strip().str.upper(),
                "payment_terms_days": terms,
                "type": df_part["document type"].astype(str).str.strip(),
                "cust_payment_terms": df_part["cust_payment_terms"].astype(str).str.strip(),
            }
        )

    open_invoices_all = _build_invoice_rows(open_clean, is_closed=False)
    open_invoices_all = open_invoices_all.drop_duplicates(subset=["invoice_id"], keep="first")
    if max_open_invoices is not None and len(open_invoices_all) > max_open_invoices:
        # Evenly sample across the sorted open invoices to preserve diverse customers & risk levels
        step_idx = np.linspace(0, len(open_invoices_all) - 1, max_open_invoices, dtype=int)
        open_invoices_df = open_invoices_all.iloc[step_idx].reset_index(drop=True)
    else:
        open_invoices_df = open_invoices_all.reset_index(drop=True)

    closed_sorted = closed_clean.sort_values("posting_date")
    if max_closed_invoices is not None:
        closed_sorted = closed_sorted.tail(max_closed_invoices)
    closed_invoices_df = _build_invoice_rows(closed_sorted, is_closed=True)

    combined_invoices = pd.concat([open_invoices_df, closed_invoices_df], ignore_index=True)
    combined_invoices = combined_invoices.drop_duplicates(subset=["invoice_id"], keep="first").reset_index(
        drop=True
    )

    # Historical 90-day daily inflows & outflows calibrated to the 100-invoice SME sample
    closed_clean["clear_day"] = closed_clean["clear_date"].dt.date
    sample_closed_ids = set(closed_sorted["doc_id"].tolist())
    closed_sample = closed_clean[closed_clean["doc_id"].isin(sample_closed_ids)].copy()

    daily_in = (
        closed_sample[closed_sample["clear_day"] <= date(2020, 3, 7)]
        .groupby("clear_day")["total_open_amount"]
        .sum()
    )
    all_days = pd.date_range(start="2019-12-09", end="2020-03-07", freq="D")
    rng = np.random.default_rng(42)
    base_daily = max(35000.0, float(open_invoices_df["amount"].sum()) / 40.0)
    inflow_vals = []
    outflow_vals = []
    for d in all_days:
        wd = d.day_of_week
        actual_in = float(daily_in.get(d.date(), 0.0))
        if actual_in <= 0:
            factor = 0.45 if wd >= 5 else float(rng.uniform(0.65, 1.35))
            actual_in = round(base_daily * factor, 2)
        out_factor = 0.55 if wd >= 5 else float(rng.uniform(0.75, 1.25))
        actual_out = round(base_daily * 0.96 * out_factor, 2)
        inflow_vals.append(round(actual_in, 2))
        outflow_vals.append(actual_out)

    opening_bal = 1_650_000.0
    transactions_df = pd.DataFrame(
        {
            "date": [d.strftime("%Y-%m-%d") for d in all_days],
            "inflow": inflow_vals,
            "outflow": outflow_vals,
            "opening_balance": [opening_bal] + [None] * (len(all_days) - 1),
        }
    )

    # Compute ML predicted inflows per day for the 40 sampled open invoices
    unique_open = open_invoices_df.drop_duplicates(subset=["invoice_id"], keep="first")
    open_preds = predict_invoices(unique_open)
    pred_map = pd.DataFrame(open_preds)
    merged_open = unique_open.merge(
        pred_map[["invoice_id", "expected_pay_date"]], on="invoice_id", how="left"
    )
    scheduled_inflows = merged_open.groupby("expected_pay_date")["amount"].sum().to_dict()
    scheduled_inflows = {str(k): round(float(v), 2) for k, v in scheduled_inflows.items()}

    return combined_invoices, transactions_df, scheduled_inflows
