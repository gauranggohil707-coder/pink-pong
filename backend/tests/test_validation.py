"""Unit tests for CSV validation service."""

import pytest

from app.services.csv_validation import (
    CsvValidationError,
    validate_invoices_csv,
    validate_transactions_csv,
)


def test_validate_invoices_missing_columns() -> None:
    csv_bytes = b"invoice_id,customer_id,amount\nINV-1,CUST-1,5000\n"
    with pytest.raises(CsvValidationError) as exc_info:
        validate_invoices_csv(csv_bytes, "invoices.csv")
    assert exc_info.value.detail == "Invalid invoices.csv"
    assert "Missing column: due_date" in exc_info.value.errors


def test_validate_invoices_bad_amount_and_date() -> None:
    csv_bytes = (
        b"invoice_id,customer_id,customer_name,invoice_date,due_date,paid_date,amount,currency,payment_terms_days,type\n"
        b"INV-1,CUST-1,ABC,not-a-date,2026-12-30,,-500,INR,30,B2B\n"
    )
    with pytest.raises(CsvValidationError) as exc_info:
        validate_invoices_csv(csv_bytes, "invoices.csv")
    assert any("invoice_date" in err for err in exc_info.value.errors)
    assert any("amount must be > 0" in err for err in exc_info.value.errors)


def test_validate_transactions_negative_flow() -> None:
    csv_bytes = b"date,inflow,outflow,opening_balance\n2026-12-01,-100,200,50000\n"
    with pytest.raises(CsvValidationError) as exc_info:
        validate_transactions_csv(csv_bytes, "transactions.csv")
    assert exc_info.value.detail == "Invalid transactions.csv"
    assert any("inflow must be >= 0" in err for err in exc_info.value.errors)
