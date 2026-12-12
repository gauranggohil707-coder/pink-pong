"""CSV column, format, and data-type validation for uploaded invoices and transactions."""

from datetime import datetime
import io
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
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%Y/%m/%d"):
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


def validate_invoices_csv(raw_bytes: bytes, filename: str = "invoices.csv") -> pd.DataFrame:
    """Validate invoices CSV bytes and return a normalized DataFrame."""
    df = _read_csv_bytes(raw_bytes, filename)
    errors: list[str] = []

    missing = [col for col in REQUIRED_INVOICE_COLUMNS if col not in df.columns]
    if missing:
        for col in missing:
            errors.append(f"Missing column: {col}")
        raise CsvValidationError(f"Invalid {filename}", errors)

    # Drop duplicate invoice_id rows, keeping the first occurrence
    df["invoice_id"] = df["invoice_id"].astype(str).str.strip()
    df = df.drop_duplicates(subset=["invoice_id"], keep="first").reset_index(drop=True)

    normalized_rows: list[dict] = []
    has_paid_date_col = "paid_date" in df.columns
    has_currency_col = "currency" in df.columns

    for idx, row in df.iterrows():
        row_num = idx + 2  # 1-based CSV line including header
        invoice_id = str(row["invoice_id"]).strip()
        customer_id = str(row["customer_id"]).strip()
        customer_name = str(row["customer_name"]).strip()
        inv_type = str(row["type"]).strip() or "B2B"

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

        currency = str(row["currency"]).strip().upper() if has_currency_col and str(row["currency"]).strip() else "INR"

        if len(errors) >= 20:
            break

        normalized_rows.append(
            {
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
        )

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
