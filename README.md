# pink-pong (`pink_pong`) — Accounts Receivable Payment Delay Prediction

Machine-learning pipeline that predicts when open B2B invoices will be paid (`delay_days = clear_date - due_in_date`), derives expected payment dates and aging buckets, and exposes a clean Python + CLI inference interface for backend integration.

---

## Project Overview

- **Problem:** Regression on `delay_days` (`0` = paid on due date, `+5` = 5 days late, `-3` = 3 days early).
- **Dataset (`data/raw/dataset.csv`):** 50,000 raw accounts-receivable invoices (`40,000` closed, `10,000` open). After dropping `1,161` exact duplicate rows (`842` closed, `319` open), **39,158** closed invoices are used for modeling and **9,681** open invoices are scored.
- **Temporal Split:** Closed invoices are sorted chronologically by `posting_date`: earliest **70%** (`27,410`) train, next **15%** (`5,874`) validation, latest **15%** (`5,874`) held-out test.
- **Selected Model:** `LightGBM` (`LGBMRegressor` with `objective="regression_l1"`), selected by validation MAE and refit on train + validation (`33,284` rows) into a single end-to-end scikit-learn `Pipeline` (`models/payment_delay_model.joblib`) that accepts raw CSV-schema records.

---

## Results Summary

### Validation Split (`n = 5,874`)

| Model / Baseline | MAE (days) | RMSE (days) | R² | Median AE | Within ±3d | Within ±7d | Late/On-Time Acc |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline: Zero Delay (`0`) | 3.6146 | 6.6592 | -0.0009 | 2.0000 | 64.91% | 91.18% | 59.21% |
| Baseline: Global Median (`0`) | 3.6146 | 6.6592 | -0.0009 | 2.0000 | 64.91% | 91.18% | 59.21% |
| Baseline: Customer Median | 2.5649 | 5.7589 | 0.2515 | 1.0000 | 79.42% | 92.59% | 74.11% |
| Ridge (`alpha=1.0`) | 2.8274 | 5.0369 | 0.4274 | 1.7126 | 72.91% | 92.66% | 68.28% |
| RandomForest | 2.5811 | 4.9496 | 0.4471 | 1.4032 | 77.87% | 92.90% | 67.36% |
| **LightGBM (`regression_l1`)** | **2.1939** | **4.7398** | **0.4929** | **0.8275** | **79.61%** | **93.07%** | **70.07%** |

### Held-Out Test Split (`n = 5,874`, `2019-12-10` to `2020-02-27`)

| Model / Baseline | MAE (days) | RMSE (days) | R² | Median AE | Within ±3d | Within ±7d | Late/On-Time Acc |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline: Zero Delay (`0`) | 4.6348 | 10.6465 | -0.0007 | 2.0000 | 63.36% | 87.49% | 60.62% |
| Baseline: Global Median (`0`) | 4.6348 | 10.6465 | -0.0007 | 2.0000 | 63.36% | 87.49% | 60.62% |
| Baseline: Customer Median | 3.2051 | 8.5321 | 0.3573 | 1.0000 | 78.28% | 91.06% | 73.19% |
| **LightGBM (`regression_l1`)** | **2.6650** | **7.8607** | **0.4545** | **0.9123** | **79.54%** | **93.85%** | **74.91%** |

Full subgroup metrics by currency and aging bucket are stored in `models/metrics.json`.

---

## Repository Structure

```
pink_pong/
├── README.md
├── INTEGRATION.md                # Backend/Frontend developer integration guide
├── requirements.txt              # Exact pinned Python dependencies
├── pytest.ini
├── data/
│   ├── raw/dataset.csv
│   └── processed/                # Cleaned closed & open CSVs
├── notebooks/
│   └── 01_eda.ipynb              # Executed EDA notebook with conclusions & plots
├── src/
│   ├── config.py                 # Paths, seed (42), column contracts, aging rules
│   ├── data_prep.py              # Cleaning, date parsing, target construction
│   ├── features.py               # Feature engineering + causal customer history
│   ├── train.py                  # Temporal split, baselines, CV tuning, test eval, save
│   ├── evaluate.py               # Metrics, subgroup breakdowns, diagnostic figures
│   └── predict.py                # Cached load_model(), predict(), and CLI
├── models/
│   ├── payment_delay_model.joblib
│   ├── metadata.json
│   └── metrics.json
├── outputs/
│   └── open_invoices_predictions.csv
├── reports/figures/              # EDA and evaluation PNG charts
├── examples/
│   ├── example_input.json
│   └── example_output.json
└── tests/
    └── test_predict.py
```

---

## Quickstart (Windows / macOS / Linux)

**Prerequisites:** Python **3.12.10** (compatible with Python 3.10+, tested on 3.12.10).

### Windows (PowerShell)
```powershell
git clone https://github.com/gauranggohil707-coder/pink-pong.git
cd pink-pong
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -v
```

### macOS / Linux
```bash
git clone https://github.com/gauranggohil707-coder/pink-pong.git
cd pink-pong
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -v
```

### Common Commands
```bash
# Run prediction CLI
python -m src.predict --input examples/example_input.json --output out.json

# Retrain pipeline, regenerate metrics/plots, and rescore open invoices
python -m src.train
```

For full backend integration instructions (`load_model()`, `predict()`, input/output schemas, and error handling), see **[INTEGRATION.md](INTEGRATION.md)**.

---

## Full-Stack Application (`backend/` & `frontend/`)

### Backend (`backend/` — FastAPI + SQLite)
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest -q
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

### Frontend (`frontend/` — React 18 + TypeScript + Tailwind + Recharts)
```powershell
cd frontend
npm install
npm run test
npm run build
npm run dev
```
Frontend app: http://localhost:5173

