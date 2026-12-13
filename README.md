# LedgerPulse — SME Financial Intelligence

AI-powered SME Cash Flow Forecasting, ML Receivables Risk Scoring, Automated Collections Agent, and Financial Copilot platform.

## Project Structure

```text
├── frontend/          # React 19 + Vite + Tailwind CSS v4 client application
│   ├── components/    # Dashboard sections, KPI strip, forecasting charts, Copilot, tables
│   ├── services/      # API client and Firebase Auth/Firestore integration
│   ├── types/         # Frontend TypeScript API contracts
│   ├── utils/         # Formatting and UI helpers
│   ├── App.tsx
│   ├── main.tsx
│   ├── index.css
│   └── index.html
├── backend/           # Express 4 API server & SQLite workspace store
│   ├── agents/        # Gemini Financial Copilot & Receivables Collections agent
│   ├── auth/          # Firebase ID token verification & isolated demo workspace middleware
│   ├── db/            # SQLite persistence (node:sqlite) & dataset ingestion
│   ├── reports/       # ExcelJS (.xlsx) and PDFKit (.pdf) ageing report exporters
│   ├── routes/        # REST API endpoints (/api/dashboard, /api/datasets, /api/reminders, /api/copilot, /api/reports)
│   ├── app.ts         # Express app factory
│   └── server.ts      # Local dev/prod HTTP server with Vite middleware
├── ml/                # Receivables payment delay ML pipeline
│   ├── analytics.ts   # Forecasting, ageing buckets, dashboard aggregations, reminder policy
│   ├── classifiers.ts # Logistic Regression, Random Forest, Gradient Boosted Trees
│   ├── metrics.ts     # ROC-AUC, precision, recall, F1, risk & ageing classification
│   ├── preprocessing.ts
│   ├── train.ts       # Stratified 80/20 training, model comparison, scoring
│   ├── run_training.ts
│   ├── ml.test.ts
│   └── saved_models/best_model.json
├── api/index.ts       # Vercel Serverless Function entrypoint
├── public/            # Bundled sample receivables dataset
└── vercel.json        # Vercel build, function bundling, and SPA/API rewrites
```

## Prerequisites

- **Node.js** `>= 22.0.0` (uses built-in `node:sqlite`)
- **npm**

## Local Setup & Run

1. Install dependencies:
   ```bash
   npm install
   ```
2. Configure environment variables:
   ```bash
   cp .env.example .env
   ```
   Set `GEMINI_API_KEY` in `.env` (required for AI Financial Copilot & Gemini-generated collection emails; demo analytics and ML scoring also work offline).
3. Start the full-stack dev server:
   ```bash
   npm run dev
   ```
4. Open [http://localhost:3000](http://localhost:3000) in your browser.

## Available Scripts

| Command | Description |
| --- | --- |
| `npm run dev` | Starts Express backend + Vite HMR middleware on port `3000` |
| `npm run build` | Builds the Vite production frontend into `dist/` |
| `npm run start` | Runs `backend/server.ts` |
| `npm run lint` | Runs TypeScript typechecking (`tsc --noEmit`) |
| `npm run ml:test` | Runs ML & analytics unit tests (`ml/ml.test.ts`) |
| `npm run ml:train` | Trains & compares classifiers on the bundled dataset and updates `ml/saved_models/best_model.json` |

## Deployment on Vercel

This repository includes `vercel.json` and `api/index.ts` for Vercel deployment:

1. Import the repository into Vercel (or run `vercel --prod`).
2. Set `GEMINI_API_KEY` in **Project Settings → Environment Variables**.
3. Ensure Node.js version is `22.x` or `24.x` (configured via `package.json` `engines.node`).
4. Deploy — static assets are served from `dist/` and `/api/*` requests route to `api/index.ts`.
