"""Central configuration, paths, constants, and aging bucket helpers for pink_pong."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

ROOT_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = ROOT_DIR / "data"
RAW_DATA_PATH = DATA_DIR / "raw" / "dataset.csv"
PROCESSED_DIR = DATA_DIR / "processed"
PROCESSED_CLOSED_PATH = PROCESSED_DIR / "closed_cleaned.csv"
PROCESSED_OPEN_PATH = PROCESSED_DIR / "open_cleaned.csv"

MODELS_DIR = ROOT_DIR / "models"
MODEL_PATH = MODELS_DIR / "payment_delay_model.joblib"
METADATA_PATH = MODELS_DIR / "metadata.json"
METRICS_PATH = MODELS_DIR / "metrics.json"

OUTPUTS_DIR = ROOT_DIR / "outputs"
OPEN_PREDICTIONS_PATH = OUTPUTS_DIR / "open_invoices_predictions.csv"

REPORTS_DIR = ROOT_DIR / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

EXAMPLES_DIR = ROOT_DIR / "examples"

RANDOM_SEED = 42

TRAIN_FRAC = 0.70
VAL_FRAC = 0.15
TEST_FRAC = 0.15

# Columns required at inference time (exact raw CSV spelling, including 'buisness_year')
REQUIRED_INPUT_COLUMNS: list[str] = [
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
]

# Full raw CSV schema (for reference / metadata documentation)
RAW_DATASET_COLUMNS: list[str] = [
    "business_code",
    "cust_number",
    "name_customer",
    "clear_date",
    "buisness_year",
    "doc_id",
    "posting_date",
    "document_create_date",
    "document_create_date.1",
    "due_in_date",
    "invoice_currency",
    "document type",
    "posting_id",
    "area_business",
    "total_open_amount",
    "baseline_create_date",
    "cust_payment_terms",
    "invoice_id",
    "isOpen",
]

# Columns dropped during cleaning (constant, 100% null, redundant, or identifiers/leakage)
DROP_CONSTANT_OR_EMPTY_COLS: list[str] = ["area_business", "posting_id"]
REDUNDANT_DATE_COLS: list[str] = ["document_create_date.1"]
LEAKAGE_AND_ID_COLS: list[str] = ["clear_date", "isOpen", "delay_days", "doc_id", "invoice_id"]

YYYYMMDD_DATE_COLS: list[str] = [
    "document_create_date",
    "due_in_date",
    "baseline_create_date",
]
ISO_DATE_COLS: list[str] = ["posting_date"]

AGING_BUCKETS: list[str] = [
    "on_time_or_early",
    "1-15",
    "16-30",
    "31-45",
    "46-60",
    "60+",
]


def assign_aging_bucket(delay_days: float) -> str:
    """Map continuous or integer delay_days into standard accounts-receivable aging buckets.

    Boundaries:
        <= 0       -> 'on_time_or_early'
        (0, 15]    -> '1-15'
        (15, 30]   -> '16-30'
        (30, 45]   -> '31-45'
        (45, 60]   -> '46-60'
        > 60       -> '60+'
    """
    if delay_days <= 0:
        return "on_time_or_early"
    if delay_days <= 15:
        return "1-15"
    if delay_days <= 30:
        return "16-30"
    if delay_days <= 45:
        return "31-45"
    if delay_days <= 60:
        return "46-60"
    return "60+"


def assign_aging_buckets(values: Iterable[float]) -> list[str]:
    """Vectorized convenience wrapper over assign_aging_bucket."""
    return [assign_aging_bucket(float(v)) for v in values]
