# Backend Integration Guide (`pink_pong`)

This guide explains how to plug the trained invoice payment-delay prediction model into your backend service. You do **not** need any machine-learning background to use it.

---

## 1. Setup & Environment

- **Exact Python version used to train & serialize the model:** `Python 3.12.10` (Python 3.10+ required; **3.12.10 recommended**).
- **Important:** Pickled/joblib models (`models/payment_delay_model.joblib`) can break if library versions differ. **Install the exact pinned versions in `requirements.txt`** (`scikit-learn==1.10.0`, `lightgbm==4.7.0`, `pandas==3.1.2`, `numpy==2.5.5`, `joblib==1.6.0`).

### Windows (PowerShell)
```powershell
git clone https://github.com/gauranggohil707-coder/pink-pong.git
cd pink-pong
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### macOS / Linux
```bash
git clone https://github.com/gauranggohil707-coder/pink-pong.git
cd pink-pong
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Verify the setup:
```bash
pytest -v
python -m src.predict --input examples/example_input.json --output out.json
```

---

## 2. How to Call `predict()` from Python

Make sure your backend runs from the `pink-pong` project root (or has `pink-pong` on `PYTHONPATH`).

```python
from src.predict import load_model, predict

# Optional: warm up the model once at server startup (predict() also caches it automatically)
load_model("models/payment_delay_model.joblib")

invoices = [
    {
        "business_code": "U001",
        "cust_number": "0200769623",
        "name_customer": "WAL-MAR associates",
        "buisness_year": 2020.0,
        "posting_date": "2020-03-12",
        "document_create_date": 20200311,
        "due_in_date": 20200327.0,
        "invoice_currency": "USD",
        "document type": "RV",
        "total_open_amount": 767.78,
        "baseline_create_date": 20200312.0,
        "cust_payment_terms": "NAH4",
        "invoice_id": 1930635649.0,
    }
]

results = predict(invoices)
print(results)
# [
#   {
#     "invoice_id": 1930635649.0,
#     "predicted_delay_days": -3.05,
#     "predicted_payment_date": "2020-03-24",
#     "aging_bucket": "on_time_or_early"
#   }
# ]
```

### Performance & Caching
- `load_model()` loads `models/payment_delay_model.joblib` **once** and caches it in memory (`_MODEL_CACHE`). Repeated `predict()` calls do **not** reload the model from disk.
- You can pass either 1 invoice (`predict([invoice])`) or a batch (`predict(many_invoices)`). Batching multiple records in one `predict()` call is faster than looping one by one.

---

## 3. Input Contract (Exact Field Names, Types, and Formats)

`predict(records)` accepts a `list[dict]` using the **exact same column names as `dataset.csv`**, including the original `'buisness_year'` spelling.

### Required Fields

| Field Name | Type | Format / Example | Notes |
|---|---|---|---|
| `business_code` | `str` | `"U001"`, `"CA02"` | Company / ERP business code |
| `cust_number` | `str` | `"0200769623"` | Customer ID (preserve leading zeros as string) |
| `name_customer` | `str` | `"WAL-MAR corp"` | Raw customer name |
| `buisness_year` | `int` or `float` | `2020` or `2020.0` | **Keep exact typo spelling `buisness_year`** |
| `posting_date` | `str` | `"2020-03-12"` | Date string (`YYYY-MM-DD`) |
| `document_create_date` | `int`, `float`, or `str` | `20200311` or `"20200311"` | `yyyymmdd` format |
| `due_in_date` | `int`, `float`, or `str` | `20200327.0` or `20200327` | `yyyymmdd` format |
| `invoice_currency` | `str` | `"USD"` or `"CAD"` | Currency code |
| `document type` | `str` | `"RV"` or `"X2"` | **Contains a space in key name** |
| `total_open_amount` | `float` or `int` | `767.78` | Non-negative invoice amount in `invoice_currency` |
| `baseline_create_date` | `int`, `float`, or `str` | `20200312.0` or `20200312` | `yyyymmdd` format |
| `cust_payment_terms` | `str` | `"NAH4"`, `"NAA8"`, `"CA10"` | Payment terms code |

### Optional / Pass-Through Fields
- `invoice_id` (`float`, `int`, `str`, or `null`): Passed through to each output dict (`null` if omitted).
- `doc_id`, `document_create_date.1`, `posting_id`, `area_business`, `clear_date`, `isOpen`: Accepted if present in full raw rows, ignored by the model.

See `examples/example_input.json` and `examples/example_output.json` for 3 real examples.

---

## 4. Output Contract

`predict()` returns a `list[dict]` in the **exact same order** as the input `records`:

| Output Field | Type | Example | Meaning |
|---|---|---|---|
| `invoice_id` | `float \| str \| null` | `1930635649.0` | Echoed from input record (`null` if omitted) |
| `predicted_delay_days` | `float` | `-3.05` | Predicted days relative to due date (`<= 0`: early/on-time, `> 0`: days late) |
| `predicted_payment_date` | `str` | `"2020-03-24"` | `due_in_date + round(predicted_delay_days)` in `YYYY-MM-DD` |
| `aging_bucket` | `str` | `"on_time_or_early"` | One of: `"on_time_or_early"`, `"1-15"`, `"16-30"`, `"31-45"`, `"46-60"`, `"60+"` |

### Aging Bucket Rules
- `"on_time_or_early"`: `predicted_delay_days <= 0`
- `"1-15"`: `0 < predicted_delay_days <= 15`
- `"16-30"`: `15 < predicted_delay_days <= 30`
- `"31-45"`: `30 < predicted_delay_days <= 45`
- `"46-60"`: `45 < predicted_delay_days <= 60`
- `"60+"`: `predicted_delay_days > 60`

---

## 5. Error Behavior (Validation)

The model validates **every record** before running inference:
- If `records` is empty or not a `list[dict]`, `predict()` raises `ValueError`.
- If **any** record is missing a required field, has `null`/empty required values, has a negative `total_open_amount`, or has an unparseable date (e.g., `"20209999"`), `predict()` raises a **`ValueError` naming the offending field**.
- **All-or-nothing batch behavior:** A single bad record in a batch causes `ValueError` for the call rather than silently returning wrong predictions. Catch `ValueError` in your API handler and return HTTP `400`/`422` with `str(err)` as the validation message.

---

## 6. CLI Usage & Retraining

### Run via CLI
```bash
python -m src.predict --input examples/example_input.json --output out.json
```

### Retrain the Model (when new labeled data is added to `data/raw/dataset.csv`)
```bash
python -m src.train
```
This re-runs cleaning, temporal splitting, baseline/model evaluation, saves updated `models/payment_delay_model.joblib`, `models/metadata.json`, `models/metrics.json`, plots in `reports/figures/`, and refreshes `outputs/open_invoices_predictions.csv`.
