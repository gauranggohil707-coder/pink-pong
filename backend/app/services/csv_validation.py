"""CSV column, format, and data-type validation for uploaded invoices and transactions."""

from datetime import datetime
import io
import re
import pandas as pd


REQUIRED_INVOICE_COLUMNS = [
    "invoice_id",
    "customer_id",
    "customer_name",
    "invoice_date",
    "due_date",
    "amount",
    "payment_terms_days",
    "type",
]

RAW_DATASET_INVOICE_COLUMNS = [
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

REQUIRED_TRANSACTION_COLUMNS = [
    "date",
    "inflow",
    "outflow",
]


class CsvValidationError(Exception):
    """Raised when an uploaded CSV fails structural or row-level checks."""

    def __init__(self, detail: str, errors: list[str]) -> None:
        super().__init__(detail)
        self.detail = detail
        self.errors = errors


def _parse_iso_date(value: object) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() == "nan":
        return None
    # Strip trailing time or .0 on yyyymmdd floats
    if re.fullmatch(r"\d{8}\.0+", text):
        text = text.split(".", 1)[0]
    for fmt in (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%m/%d/%Y",
        "%m/%d/%Y %H:%M:%S",
        "%Y%m%d",
        "%d-%m-%Y",
        "%Y/%m/%d",
    ):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _read_csv_bytes(raw_bytes: bytes, filename: str) -> pd.DataFrame:
    if not raw_bytes or not raw_bytes.strip():
        raise CsvValidationError(f"Invalid {filename}", ["File is empty"])
    try:
        df = pd.read_csv(io.BytesIO(raw_bytes), dtype=str, keep_default_na=False)
    except Exception as exc:
        raise CsvValidationError(
            f"Invalid {filename}",
            [f"Could not parse CSV file: {exc}"],
        ) from exc

    if df.empty:
        raise CsvValidationError(f"Invalid {filename}", ["CSV contains no data rows"])

    df.columns = [str(col).strip() for col in df.columns]
    return df


def _validate_raw_dataset_invoices_csv(df: pd.DataFrame, filename: str) -> pd.DataFrame:
    """Validate and normalize raw dataset.csv-schema invoice uploads."""
    df = df.drop_duplicates().reset_index(drop=True)
    errors: list[str] = []
    normalized_rows: list[dict] = []
    seen_ids: set[str] = set()

    for idx, row in df.iterrows():
        row_num = idx + 2
        raw_inv_id = str(row.get("invoice_id", "")).strip()
        raw_doc_id = str(row.get("doc_id", "")).strip()
        if raw_inv_id and raw_inv_id.lower() != "nan":
            inv_id = f"INV-{raw_inv_id.split('.')[0]}"
        elif raw_doc_id and raw_doc_id.lower() != "nan":
            inv_id = f"DOC-{raw_doc_id.split('.')[0]}"
        else:
            inv_id = f"ROW-{row_num}"

        if inv_id in seen_ids:
            continue
        seen_ids.add(inv_id)

        cust_number = str(row["cust_number"]).strip()
        name_customer = str(row["name_customer"]).strip()
        posting_dt = _parse_iso_date(row["posting_date"])
        due_dt = _parse_iso_date(row["due_in_date"])
        base_dt = _parse_iso_date(row["baseline_create_date"])
        clear_dt = _parse_iso_date(row.get("clear_date", "")) if str(row.get("clear_date", "")).strip() else None

        if not cust_number:
            errors.append(f"Row {row_num}: cust_number is required")
        if not name_customer:
            errors.append(f"Row {row_num}: name_customer is required")
        if not posting_dt:
            errors.append(f"Row {row_num}: posting_date must be a valid date")
        if not due_dt:
            errors.append(f"Row {row_num}: due_in_date must be a valid yyyymmdd date")
        if not base_dt:
            errors.append(f"Row {row_num}: baseline_create_date must be a valid yyyymmdd date")

        amount = 0.0
        try:
            amount = float(str(row["total_open_amount"]).strip())
            if amount <= 0:
                errors.append(f"Row {row_num}: total_open_amount must be > 0")
        except ValueError:
            errors.append(f"Row {row_num}: total_open_amount must be a number")

        if len(errors) >= 20:
            break

        terms_days = 0
        if due_dt and base_dt:
            terms_days = max(
                0,
                (datetime.strptime(due_dt, "%Y-%m-%d") - datetime.strptime(base_dt, "%Y-%m-%d")).days,
            )

        normalized_rows.append(
            {
                "invoice_id": inv_id,
                "customer_id": cust_number,
                "customer_name": name_customer,
                "invoice_date": posting_dt or "",
                "due_date": due_dt or "",
                "paid_date": clear_dt,
                "amount": amount,
                "currency": str(row.get("invoice_currency") or "USD").strip().upper() or "USD",
                "payment_terms_days": terms_days,
                "type": str(row.get("document type") or "RV").strip() or "RV",
                "cust_payment_terms": str(row.get("cust_payment_terms") or "").strip(),
            }
        )

    if errors:
        raise CsvValidationError(f"Invalid {filename}", errors)
    return pd.DataFrame(normalized_rows)


def validate_invoices_csv(raw_bytes: bytes, filename: str = "invoices.csv") -> pd.DataFrame:
    """Validate invoices CSV bytes (standard or raw dataset.csv schema) and normalize."""
    df = _read_csv_bytes(raw_bytes, filename)

    if all(col in df.columns for col in RAW_DATASET_INVOICE_COLUMNS):
        return _validate_raw_dataset_invoices_csv(df, filename)

    errors: list[str] = []
    missing = [col for col in REQUIRED_INVOICE_COLUMNS if col not in df.columns]
    if missing:
        for col in missing:
            errors.append(f"Missing column: {col}")
        raise CsvValidationError(f"Invalid {filename}", errors)

    df["invoice_id"] = df["invoice_id"].astype(str).str.strip()
    df = df.drop_duplicates(subset=["invoice_id"], keep="first").reset_index(drop=True)

    normalized_rows: list[dict] = []
    has_paid_date_col = "paid_date" in df.columns
    has_currency_col = "currency" in df.columns
    has_terms_code_col = "cust_payment_terms" in df.columns

    for idx, row in df.iterrows():
        row_num = idx + 2
        invoice_id = str(row["invoice_id"]).strip()
        customer_id = str(row["customer_id"]).strip()
        customer_name = str(row["customer_name"]).strip()
        inv_type = str(row["type"]).strip() or "RV"

        if not invoice_id:
            errors.append(f"Row {row_num}: invoice_id is required")
        if not customer_id:
            errors.append(f"Row {row_num}: customer_id is required")
        if not customer_name:
            errors.append(f"Row {row_num}: customer_name is required")

        invoice_date = _parse_iso_date(row["invoice_date"])
        if not invoice_date:
            errors.append(f"Row {row_num}: invoice_date must be a valid YYYY-MM-DD date")

        due_date = _parse_iso_date(row["due_date"])
        if not due_date:
            errors.append(f"Row {row_num}: due_date must be a valid YYYY-MM-DD date")

        paid_date: str | None = None
        if has_paid_date_col:
            raw_paid = str(row["paid_date"]).strip()
            if raw_paid:
                paid_date = _parse_iso_date(raw_paid)
                if not paid_date:
                    errors.append(f"Row {row_num}: paid_date must be a valid YYYY-MM-DD date")

        amount = 0.0
        try:
            amount = float(str(row["amount"]).strip())
            if amount <= 0:
                errors.append(f"Row {row_num}: amount must be > 0")
        except ValueError:
            errors.append(f"Row {row_num}: amount must be a number")

        terms = 0
        try:
            terms = int(float(str(row["payment_terms_days"]).strip()))
            if terms < 0:
                errors.append(f"Row {row_num}: payment_terms_days must be >= 0")
        except ValueError:
            errors.append(f"Row {row_num}: payment_terms_days must be an integer")

        currency = (
            str(row["currency"]).strip().upper()
            if has_currency_col and str(row["currency"]).strip()
            else "USD"
        )

        if len(errors) >= 20:
            break

        item = {
            "invoice_id": invoice_id,
            "customer_id": customer_id,
            "customer_name": customer_name,
            "invoice_date": invoice_date or "",
            "due_date": due_date or "",
            "paid_date": paid_date,
            "amount": amount,
            "currency": currency,
            "payment_terms_days": terms,
            "type": inv_type,
        }
        if has_terms_code_col and str(row["cust_payment_terms"]).strip():
            item["cust_payment_terms"] = str(row["cust_payment_terms"]).strip()
        normalized_rows.append(item)

    if errors:
        raise CsvValidationError(f"Invalid {filename}", errors)

    return pd.DataFrame(normalized_rows)


def validate_transactions_csv(raw_bytes: bytes, filename: str = "transactions.csv") -> pd.DataFrame:
    """Validate transactions CSV bytes and return a normalized DataFrame."""
    df = _read_csv_bytes(raw_bytes, filename)
    errors: list[str] = []

    missing = [col for col in REQUIRED_TRANSACTION_COLUMNS if col not in df.columns]
    if missing:
        for col in missing:
            errors.append(f"Missing column: {col}")
        raise CsvValidationError(f"Invalid {filename}", errors)

    has_opening = "opening_balance" in df.columns
    normalized_rows: list[dict] = []

    for idx, row in df.iterrows():
        row_num = idx + 2
        tx_date = _parse_iso_date(row["date"])
        if not tx_date:
            errors.append(f"Row {row_num}: date must be a valid YYYY-MM-DD date")

        inflow = 0.0
        try:
            inflow = float(str(row["inflow"]).strip())
            if inflow < 0:
                errors.append(f"Row {row_num}: inflow must be >= 0")
        except ValueError:
            errors.append(f"Row {row_num}: inflow must be a number")

        outflow = 0.0
        try:
            outflow = float(str(row["outflow"]).strip())
            if outflow < 0:
                errors.append(f"Row {row_num}: outflow must be >= 0")
        except ValueError:
            errors.append(f"Row {row_num}: outflow must be a number")

        opening_balance: float | None = None
        if has_opening:
            raw_open = str(row["opening_balance"]).strip()
            if raw_open:
                try:
                    opening_balance = float(raw_open)
                except ValueError:
                    errors.append(f"Row {row_num}: opening_balance must be a number")

        if len(errors) >= 20:
            break

        normalized_rows.append(
            {
                "date": tx_date or "",
                "inflow": inflow,
                "outflow": outflow,
                "opening_balance": opening_balance,
            }
        )

    if errors:
        raise CsvValidationError(f"Invalid {filename}", errors)

    result = pd.DataFrame(normalized_rows)
    result = result.drop_duplicates(subset=["date"], keep="first").reset_index(drop=True)
    return result
