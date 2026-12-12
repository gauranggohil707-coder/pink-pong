# Cash-Flow Agent AI CFO Chatbot (`backend/app/chatbot/`)

## Overview

Cash-Flow Agent AI CFO is a deterministic, tool-grounded financial assistant scoped to the authenticated user (`get_current_user`). The LLM never invents or computes numbers—all values, charts, tables, and alerts are produced by pure-Python tools against read-only SQLite queries and the existing LightGBM forecasting pipeline.

```
Chat UI (React) ─▶ POST /api/chat (auth + CSRF) ─▶ Orchestrator (FastAPI)
                                                       │
                          LLM Tool Loop (max 4 calls) ─┤
                                                       ▼
                     Read-Only Financial Tools (scoped by owner_id)
                                                       │
               Structured Blocks + Grounded Answer ◀───┴── Numeric Guardrails
```

## Endpoints

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/chat` | Required + CSRF | Submit a user prompt and receive grounded markdown answer, UI blocks, actions, and source labels |
| `GET` | `/api/chat/suggestions` | Required | Return starter financial questions |
| `GET` | `/api/chat/session/{session_id}` | Required | Restore persisted chat history for the authenticated user |
| `DELETE` | `/api/chat/session/{session_id}` | Required + CSRF | Clear chat history for the authenticated user |

## Deterministic Tools

- `get_cash_position` — current cash balance, 30-day inflows/outflows, net cash flow
- `get_cashflow_forecast(days)` — reuses `prediction_service.forecast_cashflow`
- `get_risky_customers(limit)` — ranks unpaid accounts by ML late probability and historical payment rate
- `get_overdue_invoices` — overdue open invoices, days overdue, and aging buckets (`1-15`, `16-30`, `31-45`, `46-60`, `60+`)
- `get_outstanding_invoices` — open unpaid receivables and at-risk totals
- `get_expected_collections(days)` — expected cash receipts grouped by ML predicted pay date
- `get_expense_breakdown(period)` — daily/weekly cash outflows (`data_quality: "partial"` when category columns are absent)
- `explain_cashflow_change(period)` — compares current vs prior period inflows, outflows, net delta, and overdue receivables
- `get_financial_alerts` — active shortfall/critical alerts plus computed risk flags
- `simulate_scenario(params)` — baseline vs simulated forecast (`sales_change_pct`, `customer_delay_days`, `one_time_expense`, `expense_change_pct`, `collection_speed_change_days`)
- `get_day_zero_date(horizon_days)` — computes Day Zero date when projected cash hits `<= 0` (or confirms safe horizon)
- `get_reminder_draft_data(customer_name, limit)` — exact invoice IDs, amounts, and dates for copyable payment reminder drafts

## UI Block Types

- `kpi_cards`
- `line_chart`
- `bar_chart`
- `pie_chart`
- `comparison_chart`
- `table`
- `warning`
- `reminder_drafts`

## Guardrails & Fallback

- **Read-only DB:** Tools wrap SQLite queries with `PRAGMA query_only = ON`.
- **Prompt-injection safety:** Untrusted DB strings (`customer_name`, etc.) are sanitized before entering LLM context.
- **Hallucination check:** `guardrails.py` verifies numeric figures in the LLM answer against tool outputs, regenerating once on mismatch and falling back to a templated summary (`status: "partial"`) if unverified.
- **API failure / missing key:** Automatically falls back to deterministic keyword routing so tool outputs and rich UI blocks still render cleanly without leaking secrets.
