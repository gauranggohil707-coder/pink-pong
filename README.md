# pink-pong (`pink_pong`) — SME Cash Flow Agent & Payment Delay Prediction

Full-stack accounts-receivable intelligence system combining:
- **`ml/`**: LightGBM payment-delay prediction pipeline trained on `ml/data/raw/dataset.csv` (`39,158` closed + `9,681` open deduplicated invoices).
- **`backend/`**: FastAPI + SQLite REST API wired directly to `ml.predict` and the real dataset.
- **`frontend/`**: React 18 + TypeScript + Tailwind + Recharts web UI (`/` upload page and `/dashboard` cash-flow & invoice-risk dashboard).

---

## Repository Structure

```
pink_pong/
├── README.md
├── .gitignore
├── ml/                             # Complete ML package, data, models, & docs
│   ├── INTEGRATION.md              # Backend integration contract & schema guide
│   ├── README / requirements.txt / pytest.ini
│   ├── predict.py                  # Unified backend bridge (ml.predict) + real dataset loader
│   ├── data/
│   │   ├── raw/dataset.csv
│   │   └── processed/              # Cleaned closed & open CSVs
│   ├── notebooks/01_eda.ipynb      # Executed EDA notebook with plots
│   ├── src/                        # config, data_prep, features, train, evaluate, predict
│   ├── models/                     # payment_delay_model.joblib, metadata.json, metrics.json
│   ├── outputs/open_invoices_predictions.csv
│   ├── reports/figures/            # EDA & test diagnostic PNG charts
│   ├── examples/                   # example_input.json, example_output.json
│   └── tests/test_predict.py
├── backend/                        # FastAPI + SQLite API server
│   ├── app/
│   │   ├── main.py                 # Seeds DB from ml/data/raw/dataset.csv via ml.predict
│   │   ├── config.py               # USE_REAL_MODEL=True by default
│   │   ├── database/               # SQLAlchemy ORM & repository
│   │   ├── routes/                 # /health, /upload, /forecast, /invoices/risk, /alerts
│   │   └── services/               # csv_validation (supports standard & raw dataset.csv), prediction_service
│   ├── requirements.txt
│   └── tests/
└── frontend/                       # React + Vite + Tailwind + Recharts UI
    ├── public/samples/             # Real sample CSVs extracted from dataset.csv
    └── src/
        ├── pages/                  # UploadPage (/) and DashboardPage (/dashboard)
        └── components/             # ForecastChart, AlertList, RiskTable, KpiCard, FileDropzone
```

---

## ML Model Summary

- **Selected Model:** `LightGBM` (`LGBMRegressor` with `objective="regression_l1"`), selected by validation MAE over `Ridge`, `RandomForest`, and 3 baselines, then refit on train + validation (`33,284` rows).
- **Held-out Test Metrics (`n = 5,874`, `2019-12-10` to `2020-02-27`):**
  - `LightGBM`: **MAE 2.6650d**, RMSE 7.8607d, R² 0.4545, Median AE 0.9123d, **79.54%** within ±3d, **93.85%** within ±7d, **74.91%** late/on-time accuracy.
  - Beats all 3 baselines (`Customer Median` MAE `3.2051d`, `Zero Delay` & `Global Median` MAE `4.6348d`).

---

## Running Locally (Windows / macOS / Linux)

**Python:** `3.12.10` (3.10+ supported) · **Node.js:** 18+

### 1. Python Environment (ML + Backend)

**Windows (PowerShell):**
```powershell
git clone https://github.com/gauranggohil707-coder/pink-pong.git
cd pink-pong
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

**macOS / Linux:**
```bash
git clone https://github.com/gauranggohil707-coder/pink-pong.git
cd pink-pong
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### 2. Run Tests
```bash
# ML tests (inside ml/)
cd ml && pytest -v

# Backend tests (inside backend/)
cd backend && pytest -v
```

### 3. Start Backend & Frontend
```bash
# Terminal 1: Backend API (http://localhost:8000)
cd backend
uvicorn app.main:app --reload --port 8000

# Terminal 2: Frontend UI (http://localhost:5173)
cd frontend
npm install
npm run test
npm run dev
```

For ML CLI & Python API details (`predict()`, retraining via `python -m src.train`), see **[ml/INTEGRATION.md](ml/INTEGRATION.md)**.
