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

---

## Authentication

Cash-Flow Agent protects all financial data endpoints (`/upload`, `/forecast`, `/invoices/risk`, `/alerts`, `/api/data/load-sample`) and `/api/chat/*` with httpOnly JWT cookies and double-submit CSRF tokens (`X-CSRF-Token`).

```
Browser (credentials: include)
   ├─▶ POST /api/auth/login or /register ──▶ sets httpOnly access_token + refresh_token + csrf_token cookies
   ├─▶ Protected API calls ──▶ get_current_user verifies JWT & scopes DB queries by owner_id
   └─▶ 401 expired access ──▶ POST /api/auth/refresh rotates refresh token in DB
```

### Environment Variables (`backend/.env` — see `backend/.env.example`)
- `JWT_SECRET` — long random signing secret for HS256 JWTs
- `ACCESS_TOKEN_MINUTES` — access token lifetime (default `15`)
- `REFRESH_TOKEN_DAYS` — refresh token lifetime (default `7`)
- `COOKIE_SECURE` — `false` for local HTTP development, `true` in HTTPS production
- `FRONTEND_ORIGIN` — allowed CORS origin (default `http://localhost:5173`)

### Creating the First User
1. Start the backend (`uvicorn app.main:app --reload --port 8000`) and frontend (`npm run dev`).
2. Visit **http://localhost:5173/signup** to register an **Owner** account (or sign in as the seeded local demo owner `demo@cashflowagent.in` / `CashFlowDemo#2026`).
3. New owners can upload CSVs on `/` or click **Load sample business data** on `/dashboard`.

### Protecting a New Backend Route
```python
from fastapi import Depends
from app.auth.dependencies import get_current_user, require_owner, verify_csrf
from app.auth.models import User

@router.get("/api/example")
def read_example(current_user: User = Depends(get_current_user)):
    ...

@router.post("/api/example")
def write_example(
    current_user: User = Depends(require_owner),
    _: None = Depends(verify_csrf),
):
    ...
```

---

## AI CFO Chatbot

Cash-Flow Agent AI CFO is a floating financial assistant visible when signed in. See **[CHATBOT.md](CHATBOT.md)** for full endpoint, tool, and UI block documentation.

### Chatbot Environment Variables (`backend/.env`)
- `GEMINI_API_KEY` — your Google Gemini API key from Google AI Studio (kept strictly server-side; deterministic keyword fallback runs when omitted)
- `CHAT_LLM_PROVIDER` — `gemini` (default; set `anthropic` if using Claude)
- `CHAT_MODEL` — `gemini-3.5-flash-lite` (default)
- `ANTHROPIC_API_KEY` — optional fallback key when `CHAT_LLM_PROVIDER=anthropic`
- `CHAT_MAX_TOKENS` — `1024`
- `CHAT_TIMEOUT_SECONDS` — `25`

### Adding a New Financial Tool
1. Implement a pure-Python read-only function scoped by `owner_id` inside `backend/app/chatbot/tools/financial_tools.py` returning `data_source`, `as_of_date`, `date_range`, and `data_quality`.
2. Register its JSON schema in `TOOL_SCHEMAS` and dispatch branch in `_execute_tool` inside `backend/app/chatbot/orchestrator.py`.
3. Optionally map its output into UI blocks in `backend/app/chatbot/blocks.py`.
