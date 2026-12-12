"""Model loading, caching, validation, batch/single prediction API, and CLI for pink_pong."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.config import MODEL_PATH, ROOT_DIR, assign_aging_bucket
from src.data_prep import parse_yyyymmdd_series, validate_raw_input_df

_MODEL_CACHE: dict[Path, Any] = {}


def _resolve_model_path(path: str | Path) -> Path:
    candidate = Path(path)
    if candidate.exists():
        return candidate.resolve()
    rel_to_root = ROOT_DIR / candidate
    if rel_to_root.exists():
        return rel_to_root.resolve()
    raise FileNotFoundError(f"Trained model file not found at '{path}' or '{rel_to_root}'.")


def load_model(path: str = "models/payment_delay_model.joblib") -> Any:
    """Load the trained scikit-learn Pipeline once and cache it in memory."""
    resolved = _resolve_model_path(path)
    if resolved not in _MODEL_CACHE:
        _MODEL_CACHE[resolved] = joblib.load(resolved)
    return _MODEL_CACHE[resolved]


def _format_invoice_id(val: Any) -> float | str | None:
    if val is None or pd.isna(val):
        return None
    if isinstance(val, (int, float, np.integer, np.floating)):
        return float(val)
    try:
        return float(val)
    except (TypeError, ValueError):
        return str(val)


def predict(
    records: list[dict[str, Any]],
    model_path: str | Path = MODEL_PATH,
) -> list[dict[str, Any]]:
    """Predict payment delay, payment date, and aging bucket for raw invoice records.

    Args:
        records: List of raw invoice dicts using the SAME column names as dataset.csv
            (including the original 'buisness_year' spelling).
        model_path: Optional path to the saved joblib Pipeline.

    Returns:
        List of prediction dicts in the same order as `records`.

    Raises:
        ValueError: If records is empty, malformed, missing required fields, or has
            unparseable dates or invalid numeric values.
    """
    if not isinstance(records, list) or len(records) == 0:
        raise ValueError("Input 'records' must be a non-empty list of invoice dictionaries.")

    for idx, rec in enumerate(records):
        if not isinstance(rec, dict):
            raise ValueError(f"Record at index {idx} must be a dict, got {type(rec).__name__}.")

    df = pd.DataFrame(records)
    validate_raw_input_df(df)

    pipeline = load_model(str(model_path))
    pred_delays = pipeline.predict(df)
    due_dates = parse_yyyymmdd_series(df["due_in_date"], "due_in_date")

    invoice_ids = (
        df["invoice_id"].tolist() if "invoice_id" in df.columns else [None] * len(records)
    )

    results: list[dict[str, Any]] = []
    for inv_id, due_dt, raw_delay in zip(invoice_ids, due_dates, pred_delays):
        delay_val = round(float(raw_delay), 2)
        rounded_days = int(round(float(raw_delay)))
        pred_date = (due_dt + pd.Timedelta(days=rounded_days)).strftime("%Y-%m-%d")
        results.append(
            {
                "invoice_id": _format_invoice_id(inv_id),
                "predicted_delay_days": delay_val,
                "predicted_payment_date": pred_date,
                "aging_bucket": assign_aging_bucket(delay_val),
            }
        )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict invoice payment delay from a JSON list of raw invoice records."
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Path to input JSON file containing a list of raw invoice records.",
    )
    parser.add_argument(
        "--output",
        required=False,
        default=None,
        help="Path to write prediction JSON output (prints to stdout if omitted).",
    )
    parser.add_argument(
        "--model",
        required=False,
        default=str(MODEL_PATH),
        help="Path to trained joblib pipeline (default: models/payment_delay_model.joblib).",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        raise FileNotFoundError(f"Input JSON file not found: {input_path}")

    with open(input_path, "r", encoding="utf-8") as f:
        payload = json.load(f)

    records = payload["records"] if isinstance(payload, dict) and "records" in payload else payload
    predictions = predict(records, model_path=args.model)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(predictions, f, indent=2)
        print(f"Wrote {len(predictions)} prediction(s) to {out_path}")
    else:
        print(json.dumps(predictions, indent=2))


if __name__ == "__main__":
    main()
