"""Unit and CLI integration tests for pink_pong inference contract."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.config import AGING_BUCKETS, EXAMPLES_DIR, ROOT_DIR
from src.predict import load_model, predict


@pytest.fixture
def example_records() -> list[dict]:
    with open(EXAMPLES_DIR / "example_input.json", "r", encoding="utf-8") as f:
        return json.load(f)


def test_load_model_is_cached() -> None:
    m1 = load_model()
    m2 = load_model()
    assert m1 is not None
    assert m1 is m2


def test_predict_example_input(example_records: list[dict]) -> None:
    outputs = predict(example_records)
    assert len(outputs) == len(example_records)

    expected_keys = {
        "invoice_id",
        "predicted_delay_days",
        "predicted_payment_date",
        "aging_bucket",
    }
    for inp, out in zip(example_records, outputs):
        assert set(out.keys()) == expected_keys
        assert out["invoice_id"] == inp["invoice_id"]
        assert isinstance(out["predicted_delay_days"], float)
        assert len(out["predicted_payment_date"]) == 10
        assert out["aging_bucket"] in AGING_BUCKETS

    with open(EXAMPLES_DIR / "example_output.json", "r", encoding="utf-8") as f:
        expected_outputs = json.load(f)
    assert outputs == expected_outputs


def test_predict_with_only_required_columns(example_records: list[dict]) -> None:
    rec = copy.deepcopy(example_records[0])
    for opt_col in ("doc_id", "posting_id", "area_business", "document_create_date.1", "invoice_id"):
        rec.pop(opt_col, None)
    outputs = predict([rec])
    assert len(outputs) == 1
    assert outputs[0]["invoice_id"] is None
    assert outputs[0]["aging_bucket"] in AGING_BUCKETS


def test_predict_unseen_customer_fallback(example_records: list[dict]) -> None:
    rec = copy.deepcopy(example_records[0])
    rec["cust_number"] = "9999999999"
    rec["name_customer"] = "BRAND NEW UNSEEN CORP"
    outputs = predict([rec])
    assert len(outputs) == 1
    assert isinstance(outputs[0]["predicted_delay_days"], float)


def test_predict_empty_records_raises() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        predict([])


def test_predict_missing_required_field_raises(example_records: list[dict]) -> None:
    bad = copy.deepcopy(example_records[0])
    bad.pop("buisness_year")
    with pytest.raises(ValueError, match="buisness_year"):
        predict([bad])


def test_predict_null_field_raises(example_records: list[dict]) -> None:
    bad = copy.deepcopy(example_records[0])
    bad["posting_date"] = None
    with pytest.raises(ValueError, match="posting_date"):
        predict([bad])


@pytest.mark.parametrize(
    "field,bad_value",
    [
        ("due_in_date", "20209999"),
        ("baseline_create_date", "not-a-date"),
        ("document_create_date", "abc"),
        ("posting_date", "99-99-9999"),
    ],
)
def test_predict_unparseable_date_raises(
    example_records: list[dict], field: str, bad_value: str
) -> None:
    good = copy.deepcopy(example_records[0])
    bad = copy.deepcopy(example_records[1])
    bad[field] = bad_value
    with pytest.raises(ValueError, match=field):
        predict([good, bad])


def test_predict_negative_amount_raises(example_records: list[dict]) -> None:
    bad = copy.deepcopy(example_records[0])
    bad["total_open_amount"] = -10.5
    with pytest.raises(ValueError, match="total_open_amount"):
        predict([bad])


def test_predict_cli(tmp_path: Path) -> None:
    out_file = tmp_path / "cli_out.json"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "src.predict",
            "--input",
            str(EXAMPLES_DIR / "example_input.json"),
            "--output",
            str(out_file),
        ],
        cwd=str(ROOT_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(data) == 3
    assert "Wrote 3 prediction(s)" in proc.stdout
