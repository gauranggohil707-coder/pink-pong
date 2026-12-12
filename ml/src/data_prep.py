"""Data loading, validation, cleaning, and target construction for pink_pong."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    DROP_CONSTANT_OR_EMPTY_COLS,
    PROCESSED_CLOSED_PATH,
    PROCESSED_DIR,
    PROCESSED_OPEN_PATH,
    RAW_DATA_PATH,
    REDUNDANT_DATE_COLS,
    REQUIRED_INPUT_COLUMNS,
)

# Trailing corporate suffixes observed in name_customer
_CUSTOMER_SUFFIX_RE = re.compile(
    r"(?:\s+(?:corporation|foundation|associates|systems|trust|corp|llc|inc|in|co|us|ltd))+$",
    flags=re.IGNORECASE,
)


def normalize_customer_name(name: Any) -> str:
    """Normalize customer names by lowercasing, collapsing spaces, and stripping legal suffixes."""
    if pd.isna(name):
        return "unknown"
    text = re.sub(r"\s+", " ", str(name).strip().lower())
    if not text:
        return "unknown"
    prev = None
    while prev != text:
        prev = text
        stripped = _CUSTOMER_SUFFIX_RE.sub("", text).strip(" ,.")
        if stripped:
            text = stripped
        else:
            break
    return text


def parse_yyyymmdd_series(series: pd.Series, col_name: str) -> pd.Series:
    """Strictly parse a Series of yyyymmdd numeric/string values to datetime64[ns] (vectorized)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        if series.isna().any():
            raise ValueError(f"Missing or NaT value in required date field '{col_name}'.")
        return series

    if series.isna().any():
        bad_idx = series.index[series.isna()].tolist()[:5]
        raise ValueError(
            f"Missing or null value in required date field '{col_name}' at index(es) {bad_idx}."
        )

    # Fast vectorized path for numeric or string yyyymmdd
    if pd.api.types.is_numeric_dtype(series):
        text_series = series.round().astype("Int64").astype(str)
    else:
        text_series = series.astype(str).str.strip().str.replace(r"\.0+$", "", regex=True)

    dt = pd.to_datetime(text_series, format="%Y%m%d", errors="coerce")
    if dt.isna().any():
        # Try general parsing on failed rows, else raise naming the field
        bad_mask = dt.isna()
        fallback = pd.to_datetime(series[bad_mask], errors="coerce")
        if fallback.isna().any():
            bad_idx = series.index[bad_mask][fallback.isna()].tolist()[:5]
            bad_val = series.loc[bad_idx[0]]
            raise ValueError(
                f"Unparseable date '{bad_val}' in field '{col_name}' at index(es) {bad_idx}. "
                "Expected yyyymmdd (e.g., 20200210)."
            )
        dt.loc[bad_mask] = fallback
    return dt


def parse_iso_date_series(series: pd.Series, col_name: str) -> pd.Series:
    """Strictly parse a Series of date strings (e.g., '2020-01-26') to datetime64[ns] (vectorized)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        if series.isna().any():
            raise ValueError(f"Missing or NaT value in required date field '{col_name}'.")
        return series

    if series.isna().any():
        bad_idx = series.index[series.isna()].tolist()[:5]
        raise ValueError(
            f"Missing or null value in required date field '{col_name}' at index(es) {bad_idx}."
        )

    dt = pd.to_datetime(series, format="mixed", errors="coerce")
    if dt.isna().any():
        bad_idx = series.index[dt.isna()].tolist()[:5]
        bad_val = series.loc[bad_idx[0]]
        raise ValueError(
            f"Unparseable date '{bad_val}' in field '{col_name}' at index(es) {bad_idx}. "
            "Expected YYYY-MM-DD or MM/DD/YYYY."
        )
    return dt


def validate_raw_input_df(df: pd.DataFrame) -> None:
    """Validate that raw inference records contain all required fields with non-null, valid types."""
    if df.empty:
        raise ValueError("Input records cannot be empty.")

    missing_cols = [c for c in REQUIRED_INPUT_COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"Missing required input field(s): {', '.join(missing_cols)}.")

    for col in REQUIRED_INPUT_COLUMNS:
        null_mask = df[col].isna()
        if df[col].dtype == object or pd.api.types.is_string_dtype(df[col]):
            empty_mask = df[col].astype(str).str.strip().isin(["", "nan", "None", "null", "NaN"])
            null_mask = null_mask | empty_mask
        if null_mask.any():
            bad_rows = df.index[null_mask].tolist()[:5]
            raise ValueError(
                f"Missing or empty value in required field '{col}' at record index(es) {bad_rows}."
            )

    # Validate numeric fields
    for num_col in ("buisness_year", "total_open_amount"):
        converted = pd.to_numeric(df[num_col], errors="coerce")
        if converted.isna().any():
            bad_rows = df.index[converted.isna()].tolist()[:5]
            raise ValueError(
                f"Non-numeric value in field '{num_col}' at record index(es) {bad_rows}."
            )
        if num_col == "total_open_amount" and (converted < 0).any():
            raise ValueError("Field 'total_open_amount' cannot be negative.")

    # Validate date fields
    parse_iso_date_series(df["posting_date"], "posting_date")
    for col in ("document_create_date", "due_in_date", "baseline_create_date"):
        parse_yyyymmdd_series(df[col], col)


def clean_dataframe(df: pd.DataFrame, compute_target: bool = False) -> pd.DataFrame:
    """Clean raw invoice rows into standardized types, parsed dates, and optional delay_days target.

    Note on document_create_date.1:
        In EDA we observed document_create_date.1 equals posting_date in 99.988% of rows
        (differing only on 6 'X2' rows), whereas document_create_date is the initial
        creation date preceding posting_date by 0-1 days. Hence document_create_date.1
        is dropped as redundant and document_create_date is retained.
    """
    validate_raw_input_df(df)
    out = df.copy()

    # Drop constant/empty/redundant columns when present
    cols_to_drop = [
        c for c in (DROP_CONSTANT_OR_EMPTY_COLS + REDUNDANT_DATE_COLS) if c in out.columns
    ]
    if cols_to_drop:
        out = out.drop(columns=cols_to_drop)

    # Rename typo column for clean internal use
    out = out.rename(columns={"buisness_year": "business_year"})
    out["business_year"] = pd.to_numeric(out["business_year"], errors="raise").astype(int)
    out["total_open_amount"] = pd.to_numeric(out["total_open_amount"], errors="raise").astype(float)

    # Parse dates
    out["posting_date"] = parse_iso_date_series(out["posting_date"], "posting_date")
    out["document_create_date"] = parse_yyyymmdd_series(
        out["document_create_date"], "document_create_date"
    )
    out["due_in_date"] = parse_yyyymmdd_series(out["due_in_date"], "due_in_date")
    out["baseline_create_date"] = parse_yyyymmdd_series(
        out["baseline_create_date"], "baseline_create_date"
    )

    # Standardize categorical text fields
    for cat_col in (
        "business_code",
        "cust_number",
        "invoice_currency",
        "document type",
        "cust_payment_terms",
    ):
        out[cat_col] = out[cat_col].astype(str).str.strip()

    # Normalize Excel-stripped leading zeros on purely numeric customer IDs
    is_digits = out["cust_number"].str.isdigit()
    out.loc[is_digits, "cust_number"] = out.loc[is_digits, "cust_number"].str.lstrip("0").replace("", "0")

    out["customer_group"] = out["name_customer"].map(normalize_customer_name)

    if compute_target:
        if "clear_date" not in out.columns:
            raise ValueError("Cannot compute 'delay_days': 'clear_date' column is missing.")
        out["clear_date"] = parse_iso_date_series(out["clear_date"], "clear_date")
        out["delay_days"] = (out["clear_date"] - out["due_in_date"]).dt.days.astype(int)

    return out


def load_and_clean(
    path: str | Path = RAW_DATA_PATH,
    save_processed: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Load raw dataset.csv, drop exact duplicates, clean closed & open subsets, and optionally save."""
    raw_df = pd.read_csv(path)
    raw_count = len(raw_df)
    n_exact_duplicates = int(raw_df.duplicated().sum())

    dedup_df = raw_df.drop_duplicates().reset_index(drop=True)
    closed_raw = dedup_df[dedup_df["isOpen"] == 0].copy().reset_index(drop=True)
    open_raw = dedup_df[dedup_df["isOpen"] == 1].copy().reset_index(drop=True)

    closed_clean = clean_dataframe(closed_raw, compute_target=True)
    open_clean = clean_dataframe(open_raw, compute_target=False)

    if save_processed:
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        closed_clean.to_csv(PROCESSED_CLOSED_PATH, index=False)
        open_clean.to_csv(PROCESSED_OPEN_PATH, index=False)

    report = {
        "raw_rows": raw_count,
        "exact_duplicates_removed": n_exact_duplicates,
        "deduplicated_rows": len(dedup_df),
        "closed_rows_cleaned": len(closed_clean),
        "open_rows_cleaned": len(open_clean),
        "closed_duplicates_removed": int((raw_df["isOpen"] == 0).sum()) - len(closed_clean),
        "open_duplicates_removed": int((raw_df["isOpen"] == 1).sum()) - len(open_clean),
    }
    return closed_clean, open_clean, report


if __name__ == "__main__":
    closed_df, open_df, summary = load_and_clean()
    print("Data prep summary:", summary)
    print("Closed shape:", closed_df.shape, "| delay_days mean:", round(closed_df["delay_days"].mean(), 3))
    print("Open shape:", open_df.shape)
