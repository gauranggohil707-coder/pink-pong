"""AI CFO orchestrator: tool-calling loop, guardrails, history, and deterministic fallback."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import json
import logging
import re
from typing import Any
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.security import utc_now_iso
from app.chatbot.blocks import _format_inr, build_blocks_and_actions
from app.chatbot.guardrails import sanitize_tool_payload, verify_answer_numbers
from app.chatbot.llm_client import (
    LLMClientProtocol,
    LLMUnavailableError,
    create_default_llm_client,
)
from app.chatbot.models import ChatMessage, ChatSession
from app.chatbot.prompts import SYSTEM_PROMPT
from app.chatbot.schemas import ChatResponse
from app.chatbot.tools.financial_tools import (
    explain_cashflow_change,
    get_cash_position,
    get_cashflow_forecast,
    get_day_zero_date,
    get_expected_collections,
    get_expense_breakdown,
    get_financial_alerts,
    get_outstanding_invoices,
    get_overdue_invoices,
    get_reminder_draft_data,
    get_risky_customers,
)
from app.chatbot.tools.simulation import simulate_scenario
from app.config import settings


logger = logging.getLogger(__name__)
MAX_TOOL_CALLS = 4
HISTORY_LIMIT = 10

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_cash_position",
        "description": "Get current cash balance, recent 30-day inflows/outflows, and net cash flow.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_cashflow_forecast",
        "description": "Get projected daily cash balance, minimum balance, and alerts for 1 to 90 days.",
        "input_schema": {
            "type": "object",
            "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 90}},
            "required": [],
        },
    },
    {
        "name": "get_risky_customers",
        "description": "Get customers ranked by late-payment probability and payment history.",
        "input_schema": {
            "type": "object",
            "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 25}},
            "required": [],
        },
    },
    {
        "name": "get_overdue_invoices",
        "description": "Get overdue unpaid invoices, days overdue, aging buckets, and totals.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_outstanding_invoices",
        "description": "Get all open unpaid invoices and total receivable amount.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_expected_collections",
        "description": "Get expected cash collections over the next N days using ML predicted payment dates.",
        "input_schema": {
            "type": "object",
            "properties": {"days": {"type": "integer", "minimum": 1, "maximum": 90}},
            "required": [],
        },
    },
    {
        "name": "get_expense_breakdown",
        "description": "Get cash outflows/expenses summary for a period such as 7d, 30d, 60d, or 90d.",
        "input_schema": {
            "type": "object",
            "properties": {"period": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "explain_cashflow_change",
        "description": "Explain drivers behind cash flow improvement or decline between periods.",
        "input_schema": {
            "type": "object",
            "properties": {"period": {"type": "string"}},
            "required": [],
        },
    },
    {
        "name": "get_financial_alerts",
        "description": "Get active cash shortfall/critical alerts and computed risk flags.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_day_zero_date",
        "description": "Find the Day Zero date when projected cash runs out (hits <= 0), if ever in 90 days.",
        "input_schema": {
            "type": "object",
            "properties": {"horizon_days": {"type": "integer", "minimum": 1, "maximum": 90}},
            "required": [],
        },
    },
    {
        "name": "get_reminder_draft_data",
        "description": "Get overdue/at-risk customer invoice figures to draft payment reminder emails.",
        "input_schema": {
            "type": "object",
            "properties": {
                "customer_name": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": [],
        },
    },
    {
        "name": "simulate_scenario",
        "description": "Run a what-if cash flow simulation with sales/expense changes, customer delays, or one-time purchases.",
        "input_schema": {
            "type": "object",
            "properties": {
                "sales_change_pct": {"type": "number"},
                "customer_delay_days": {"type": "integer"},
                "customer_name": {"type": "string"},
                "one_time_expense": {"type": "number"},
                "one_time_expense_day": {"type": "integer"},
                "expense_change_pct": {"type": "number"},
                "collection_speed_change_days": {"type": "integer"},
                "horizon_days": {"type": "integer", "minimum": 1, "maximum": 90},
            },
            "required": [],
        },
    },
]


def _execute_tool(name: str, args: dict[str, Any], db: Session, owner_id: int) -> dict[str, Any]:
    if name == "get_cash_position":
        return get_cash_position(db, owner_id)
    if name == "get_cashflow_forecast":
        return get_cashflow_forecast(db, owner_id, days=int(args.get("days", 30)))
    if name == "get_risky_customers":
        return get_risky_customers(db, owner_id, limit=int(args.get("limit", 10)))
    if name == "get_overdue_invoices":
        return get_overdue_invoices(db, owner_id)
    if name == "get_outstanding_invoices":
        return get_outstanding_invoices(db, owner_id)
    if name == "get_expected_collections":
        return get_expected_collections(db, owner_id, days=int(args.get("days", 30)))
    if name == "get_expense_breakdown":
        return get_expense_breakdown(db, owner_id, period=str(args.get("period", "30d")))
    if name == "explain_cashflow_change":
        return explain_cashflow_change(db, owner_id, period=str(args.get("period", "30d")))
    if name == "get_financial_alerts":
        return get_financial_alerts(db, owner_id)
    if name == "get_day_zero_date":
        return get_day_zero_date(db, owner_id, horizon_days=int(args.get("horizon_days", 90)))
    if name == "get_reminder_draft_data":
        return get_reminder_draft_data(
            db,
            owner_id,
            customer_name=args.get("customer_name"),
            limit=int(args.get("limit", 5)),
        )
    if name == "simulate_scenario":
        return simulate_scenario(
            db,
            owner_id,
            sales_change_pct=float(args.get("sales_change_pct", 0.0)),
            customer_delay_days=int(args.get("customer_delay_days", 0)),
            customer_name=args.get("customer_name"),
            one_time_expense=float(args.get("one_time_expense", 0.0)),
            one_time_expense_day=int(args.get("one_time_expense_day", 1)),
            expense_change_pct=float(args.get("expense_change_pct", 0.0)),
            collection_speed_change_days=int(args.get("collection_speed_change_days", 0)),
            horizon_days=int(args.get("horizon_days", 30)),
        )
    return {"tool_name": name, "data_quality": "missing", "note": f"Unknown tool: {name}"}


def _run_tool_with_timeout(
    name: str, args: dict[str, Any], db: Session, owner_id: int
) -> dict[str, Any]:
    with ThreadPoolExecutor(max_workers=1) as pool:
        fut = pool.submit(_execute_tool, name, args, db, owner_id)
        try:
            return fut.result(timeout=float(settings.CHAT_TIMEOUT_SECONDS))
        except FuturesTimeoutError:
            return {
                "tool_name": name,
                "data_quality": "missing",
                "note": f"Tool {name} timed out.",
            }


def _is_hinglish_or_hindi(text: str) -> bool:
    if re.search(r"[\u0900-\u097F]", text):
        return True
    hinglish_words = {
        "mera",
        "meri",
        "mere",
        "kya",
        "kitna",
        "kitne",
        "kab",
        "kaisa",
        "kaise",
        "kyu",
        "kyun",
        "paisa",
        "paise",
        "batao",
        "dikhao",
        "agar",
        "kam",
        "zyada",
        "khatam",
        "bhejo",
        "udhar",
        "mahine",
    }
    tokens = set(re.findall(r"[a-z]+", text.lower()))
    return len(tokens & hinglish_words) >= 2 or bool(tokens & {"hinglish", "hindi"})


def _parse_indian_rupee_amount(text: str) -> float:
    lakh_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lac|l)\b", text, re.IGNORECASE)
    if lakh_match:
        return float(lakh_match.group(1)) * 100_000.0
    cr_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", text, re.IGNORECASE)
    if cr_match:
        return float(cr_match.group(1)) * 10_000_000.0
    num_match = re.search(r"₹\s*([\d,]+(?:\.\d+)?)", text)
    if num_match:
        return float(num_match.group(1).replace(",", ""))
    return 0.0


def _detect_horizon_days(text: str, default: int = 30) -> int:
    match = re.search(r"\b(30|60|90|7|14|45)\s*days?\b", text, re.IGNORECASE)
    if match:
        return int(match.group(1))
    if "60" in text:
        return 60
    if "90" in text:
        return 90
    return default


def _build_templated_summary(
    tool_results: list[dict[str, Any]],
    hinglish: bool = False,
) -> str:
    """Create a strictly tool-grounded markdown answer when LLM is unavailable or fails guardrails."""
    if not tool_results:
        return (
            "Mujhe thodi aur clarity chahiye — kya aap cash position, 30-day forecast, overdue invoices, ya what-if simulation ke baare mein pooch rahe hain?"
            if hinglish
            else "Could you clarify what you would like to check—for example your current cash position, 30-day forecast, risky customers, overdue invoices, or a what-if simulation?"
        )

    parts: list[str] = []
    for res in tool_results:
        tool = res.get("tool_name")
        if res.get("needs_clarification") and res.get("clarifying_question"):
            return str(res["clarifying_question"])

        if res.get("data_quality") == "missing":
            parts.append(str(res.get("note") or "Required financial data is not available yet."))
            continue

        if tool == "get_cash_position":
            bal = _format_inr(res["current_balance"])
            in30 = _format_inr(res["last_30d_inflows"])
            out30 = _format_inr(res["last_30d_outflows"])
            net30 = _format_inr(res["last_30d_net"])
            if hinglish:
                parts.append(
                    f"Abhi aapka current cash balance **{bal}** hai (as of {res['as_of_date']}). "
                    f"Pichle 30 dino mein inflows **{in30}** aur outflows **{out30}** rahe (net **{net30}**).\n\n"
                    f"**Recommendations:**\n1. High-risk unpaid invoices par follow-up karein.\n2. Next 30 days ke forecasted dip par nazar rakhein."
                )
            else:
                parts.append(
                    f"Your current cash balance is **{bal}** as of {res['as_of_date']}. "
                    f"Over the last 30 days, inflows totaled **{in30}** and outflows totaled **{out30}** (net **{net30}**).\n\n"
                    f"**Recommendations:**\n1. Follow up on overdue and high-risk receivables early.\n2. Keep a cash buffer above upcoming shortfall dates."
                )

        elif tool == "get_cashflow_forecast":
            end_bal = _format_inr(res["ending_balance"])
            min_bal = _format_inr(res["min_balance"])
            if hinglish:
                parts.append(
                    f"Agle **{res['horizon_days']} dino** ke end tak projected balance **{end_bal}** hai. "
                    f"Sabse kam balance **{min_bal}** ({res['min_balance_date']}) par project ho raha hai.\n\n"
                    f"**Recommendations:**\n1. {res['min_balance_date']} se pehle pending collections accelerate karein.\n2. Non-essential outflows ko thoda defer karein."
                )
            else:
                parts.append(
                    f"Over the next **{res['horizon_days']} days**, your projected ending balance is **{end_bal}** "
                    f"(range {_format_inr(res['ending_lower'])} – {_format_inr(res['ending_upper'])}). "
                    f"The lowest projected balance is **{min_bal}** on **{res['min_balance_date']}**.\n\n"
                    f"**Recommendations:**\n1. Prioritize collections ahead of {res['min_balance_date']}.\n2. Review any shortfall alerts in the forecast window."
                )

        elif tool == "get_risky_customers":
            top = res.get("customers", [])[:3]
            summary = ", ".join(
                f"**{c['customer']}** ({int(round(c['max_late_probability'] * 100))}% risk, {_format_inr(c['at_risk_amount'])})"
                for c in top
            )
            parts.append(
                f"Top customers by payment delay risk across **{res['total_open_customers']}** open accounts: {summary}.\n\n"
                f"**Recommendations:**\n1. Send reminders to the top 3 high-risk accounts today.\n2. Confirm payment dates on overdue balances."
            )

        elif tool == "get_overdue_invoices":
            parts.append(
                f"You have **{res['overdue_count']}** overdue invoices totaling **{_format_inr(res['total_overdue_amount'])}** as of {res['as_of_date']}.\n\n"
                f"**Recommendations:**\n1. Prioritize the oldest aging bucket first.\n2. Ask Cash-Flow Agent AI CFO to draft reminder emails for these customers."
            )

        elif tool == "get_outstanding_invoices":
            parts.append(
                f"You currently have **{res['open_count']}** open invoices totaling **{_format_inr(res['total_open_amount'])}** "
                f"(**{res['at_risk_count']}** flagged above 50% late risk worth **{_format_inr(res['at_risk_amount'])}**)."
            )

        elif tool == "get_expected_collections":
            parts.append(
                f"Based on ML predicted payment dates, expected collections over the next **{res['horizon_days']} days** "
                f"total **{_format_inr(res['total_expected_amount'])}** across **{res['invoice_count']}** invoices "
                f"(plus **{_format_inr(res['overdue_predicted_amount'])}** across {res['overdue_predicted_count']} past-due predicted invoices)."
            )

        elif tool == "get_expense_breakdown":
            parts.append(
                f"Total cash outflows over the last **{res['period_days']} days** were **{_format_inr(res['total_outflows'])}** "
                f"(average **{_format_inr(res['avg_daily_outflow'])}/day**). Note: {res['note']}"
            )

        elif tool == "explain_cashflow_change":
            if res.get("previous_net") is not None:
                parts.append(
                    f"Cash flow is **{res['direction']}** over the last {res['period_days']} days: "
                    f"net cash changed by **{_format_inr(res['net_delta'])}** "
                    f"(from **{_format_inr(res['previous_net'])}** to **{_format_inr(res['current_net'])}**). "
                    f"Inflows shifted by **{_format_inr(res['inflow_delta'])}**, outflows by **{_format_inr(res['outflow_delta'])}**, "
                    f"and overdue receivables currently stand at **{_format_inr(res['overdue_total'])}**."
                )
            else:
                parts.append(str(res.get("note") or ""))

        elif tool == "get_financial_alerts":
            parts.append(
                f"There are **{len(res.get('alerts', []))}** forecast alert(s), **{res.get('overdue_count', 0)}** overdue invoices "
                f"(**{_format_inr(res.get('overdue_amount', 0))}**), and **{res.get('at_risk_count', 0)}** high-risk invoices "
                f"(**{_format_inr(res.get('at_risk_amount', 0))}**)."
            )

        elif tool == "get_day_zero_date":
            if res.get("runs_out_in_window"):
                parts.append(
                    f"At the current rate, cash runs out on **{res['day_zero_date']}** "
                    f"(in **{res['days_until_zero']} days**)."
                )
            else:
                parts.append(
                    f"Cash never runs out within the **{res.get('horizon_days', 90)}-day** forecast window. "
                    f"The lowest projected balance is **{_format_inr(res.get('min_balance', 0))}** on **{res.get('min_balance_date', '')}**."
                )

        elif tool == "get_reminder_draft_data":
            drafts = res.get("drafts", [])
            names = ", ".join(f"**{d['customer']}** ({_format_inr(d['total_amount'])})" for d in drafts)
            parts.append(
                f"Prepared **{len(drafts)}** polite payment reminder draft(s) using your latest invoice records for: {names}. "
                f"Use the Copy buttons below to review and send—no emails are sent automatically."
            )

        elif tool == "simulate_scenario":
            base = res["baseline"]
            sim = res["simulated"]
            assumptions_text = " ".join(res.get("assumptions", []))
            parts.append(
                f"**What-If Simulation ({res['horizon_days']} days):** {assumptions_text}\n\n"
                f"- **Ending balance:** {_format_inr(base['ending_balance'])} → **{_format_inr(sim['ending_balance'])}** (impact: {_format_inr(res['delta_ending_balance'])})\n"
                f"- **Minimum balance:** {_format_inr(base['min_balance'])} → **{_format_inr(sim['min_balance'])}** (on {sim['min_balance_date']})\n"
                f"- **Negative-balance days:** {base['negative_balance_days']} → {sim['negative_balance_days']}\n\n"
                f"**Recommendations:**\n1. Build a contingency reserve if minimum balance drops near shortfall thresholds.\n2. Accelerate collections from high-risk customers before large outlays."
            )

    return "\n\n".join(p for p in parts if p)


def _fallback_select_tools(
    message: str,
    history: list[ChatMessage],
) -> tuple[list[tuple[str, dict[str, Any]]], str | None]:
    """Deterministic keyword/intent router used when LLM is unavailable or unconfigured."""
    text = message.lower().strip()

    # Out-of-scope check
    finance_keywords = {
        "cash", "balance", "forecast", "predict", "invoice", "invoices", "overdue",
        "risk", "risky", "customer", "customers", "collect", "collection", "collections",
        "expense", "expenses", "outflow", "inflow", "decline", "declining", "drop",
        "alert", "alerts", "shortfall", "what if", "what-if", "simulate", "simulation",
        "sales", "delay", "machinery", "purchase", "buy", "lakh", "crore", "₹",
        "day zero", "run out", "runs out", "reminder", "draft", "email",
        "chart", "graph", "days", "60", "90", "30", "paisa", "paise", "udhar",
        "khatam", "batao", "mera", "kaisa", "mahine",
    }
    tokens = set(re.findall(r"[a-z0-9]+", text))
    has_finance = bool(tokens & finance_keywords) or "₹" in text or "what if" in text or "day zero" in text or "run out" in text

    out_of_scope_markers = ("weather", "cricket", "movie", "recipe", "joke", "poem", "capital of")
    if any(m in text for m in out_of_scope_markers) and not has_finance:
        return [], (
            "I'm Cash-Flow Agent AI CFO, focused on your business cash flow, invoices, and financial forecasts. "
            "I can't help with non-financial topics—try asking about your current cash position, 30-day forecast, or risky customers."
        )

    # What-if simulations
    if any(k in text for k in ("what if", "what-if", "simulat", "agar")):
        sales_match = re.search(r"sales.*?(?:decrease|drop|fall|down|decline|kam).*?(\d+(?:\.\d+)?)\s*%", text)
        sales_inc = re.search(r"sales.*?(?:increase|grow|rise|up).*?(\d+(?:\.\d+)?)\s*%", text)
        delay_match = re.search(r"delay[s]?.*?(\d+)\s*days?", text)
        expense_amt = _parse_indian_rupee_amount(message) if any(k in text for k in ("purchase", "buy", "machinery", "equipment", "spend")) else 0.0

        params: dict[str, Any] = {"horizon_days": _detect_horizon_days(text, 30)}
        if sales_match:
            params["sales_change_pct"] = -float(sales_match.group(1))
        elif sales_inc:
            params["sales_change_pct"] = float(sales_inc.group(1))
        if delay_match:
            params["customer_delay_days"] = int(delay_match.group(1))
            if "biggest" in text or "largest" in text or "top" in text:
                params["customer_name"] = "biggest"
        if expense_amt > 0:
            params["one_time_expense"] = expense_amt

        if len(params) == 1:
            return [], (
                "What scenario would you like to simulate? For example: "
                "\"What if my sales decrease by 20%?\", \"What if my biggest customer delays by 15 days?\", "
                "or \"What if I purchase machinery worth ₹5 lakh?\""
            )
        return [("simulate_scenario", params)], None

    # Phase C: Day Zero
    if "day zero" in text or "run out" in text or "runs out" in text or "khatam" in text:
        return [("get_day_zero_date", {"horizon_days": 90})], None

    # Phase C: Payment reminder drafts
    if any(k in text for k in ("reminder", "draft", "follow-up", "follow up", "email")):
        return [("get_reminder_draft_data", {"limit": 5})], None

    # Follow-ups referencing previous assistant context ("show that as a chart", "and for 60 days?")
    if re.search(r"\b(60|90)\s*days?\b", text) and len(text.split()) <= 6:
        days = _detect_horizon_days(text, 60)
        return [("get_cashflow_forecast", {"days": days})], None

    if "chart" in text and len(text.split()) <= 7:
        last_assistant = next((m for m in reversed(history) if m.role == "assistant"), None)
        if last_assistant and last_assistant.data_sources_json:
            if "get_risky_customers" in last_assistant.data_sources_json:
                return [("get_risky_customers", {"limit": 10})], None
            if "get_overdue_invoices" in last_assistant.data_sources_json:
                return [("get_overdue_invoices", {})], None
        return [("get_cashflow_forecast", {"days": 30})], None

    # Core 8 questions
    if any(k in text for k in ("why", "declin", "drop", "change", "driver", "kyu", "kyun")):
        return [("explain_cashflow_change", {"period": "30d"})], None
    if any(k in text for k in ("forecast", "predict", "next 30", "next 60", "next 90", "projection")):
        return [("get_cashflow_forecast", {"days": _detect_horizon_days(text, 30)})], None
    if any(k in text for k in ("risky", "payment risk", "highest risk", "late")):
        return [("get_risky_customers", {"limit": 10})], None
    if "overdue" in text:
        return [("get_overdue_invoices", {})], None
    if any(k in text for k in ("collect", "expected to collect", "receivable")):
        return [("get_expected_collections", {"days": _detect_horizon_days(text, 30)})], None
    if any(k in text for k in ("expense", "outflow", "spending", "biggest cost")):
        return [("get_expense_breakdown", {"period": "30d"})], None
    if any(k in text for k in ("alert", "worry", "financial risk", "warning", "shortfall")):
        return [("get_financial_alerts", {})], None
    if any(k in text for k in ("outstanding", "open invoice")):
        return [("get_outstanding_invoices", {})], None
    if any(k in text for k in ("cash position", "current cash", "current balance", "cash", "paisa", "balance")):
        return [("get_cash_position", {})], None

    # Broad open-ended business/financial questions ("how is my business doing", "summary", "advice", "working capital", etc.)
    broad_finance_markers = (
        "summary", "overview", "health", "status", "advice", "recommend", "improve",
        "suggest", "report", "business", "company", "profit", "working capital",
        "revenue", "sales", "liquidity", "kaisa", "haal", "bata", "karna chahiye",
    )
    if any(k in text for k in broad_finance_markers) or len(text.split()) >= 4:
        return [
            ("get_cash_position", {}),
            ("get_cashflow_forecast", {"days": 30}),
            ("get_risky_customers", {"limit": 5}),
            ("get_financial_alerts", {}),
        ], None

    return [], (
        "Could you clarify what you'd like to check? You can ask about your current cash position, "
        "30-day forecast, risky customers, overdue invoices, expected collections, or run a what-if simulation."
    )


def _get_or_create_session(db: Session, owner_id: int, session_id: str) -> ChatSession:
    existing = db.execute(
        select(ChatSession).where(
            ChatSession.owner_id == owner_id, ChatSession.session_id == session_id
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    now = utc_now_iso()
    session = ChatSession(
        owner_id=owner_id,
        session_id=session_id,
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def get_session_history(db: Session, owner_id: int, session_id: str) -> list[dict[str, Any]]:
    session = db.execute(
        select(ChatSession).where(
            ChatSession.owner_id == owner_id, ChatSession.session_id == session_id
        )
    ).scalar_one_or_none()
    if session is None:
        return []
    rows = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_db_id == session.id, ChatMessage.owner_id == owner_id)
            .order_by(ChatMessage.id.asc())
        )
        .scalars()
        .all()
    )
    items = []
    for row in rows:
        items.append(
            {
                "id": row.id,
                "role": row.role,
                "content": row.content,
                "blocks": json.loads(row.blocks_json) if row.blocks_json else [],
                "actions": json.loads(row.actions_json) if row.actions_json else [],
                "data_sources": json.loads(row.data_sources_json) if row.data_sources_json else [],
                "as_of_date": row.as_of_date,
                "status": row.status,
                "created_at": row.created_at,
            }
        )
    return items


def clear_session_history(db: Session, owner_id: int, session_id: str) -> None:
    session = db.execute(
        select(ChatSession).where(
            ChatSession.owner_id == owner_id, ChatSession.session_id == session_id
        )
    ).scalar_one_or_none()
    if session is not None:
        db.execute(delete(ChatSession).where(ChatSession.id == session.id))
        db.commit()


def run_chat_turn(
    db: Session,
    owner_id: int,
    session_id: str,
    message: str,
    llm_client: LLMClientProtocol | None = None,
) -> ChatResponse:
    """Execute one authenticated chat turn with tool calling, guardrails, and persistence."""
    chat_session = _get_or_create_session(db, owner_id, session_id)
    prior_messages = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.session_db_id == chat_session.id, ChatMessage.owner_id == owner_id)
            .order_by(ChatMessage.id.desc())
            .limit(HISTORY_LIMIT)
        )
        .scalars()
        .all()
    )
    history = list(reversed(prior_messages))

    client = llm_client or create_default_llm_client()
    prefer_chart = "chart" in message.lower() or "graph" in message.lower()
    hinglish = _is_hinglish_or_hindi(message)

    llm_messages: list[dict[str, Any]] = [
        {"role": m.role, "content": m.content} for m in history
    ]
    llm_messages.append({"role": "user", "content": message})

    tool_results: list[dict[str, Any]] = []
    tool_names_used: list[str] = []
    answer_text = ""
    status = "ok"
    used_fallback = False

    try:
        calls_executed = 0
        while True:
            turn = client.generate(SYSTEM_PROMPT, llm_messages, TOOL_SCHEMAS)
            if not turn.tool_calls or calls_executed >= MAX_TOOL_CALLS:
                answer_text = turn.text
                break

            assistant_blocks: list[dict[str, Any]] = []
            if turn.text:
                assistant_blocks.append({"type": "text", "text": turn.text})
            for tc in turn.tool_calls:
                tc_block: dict[str, Any] = {
                    "type": "tool_use",
                    "id": tc.id,
                    "name": tc.name,
                    "input": tc.arguments,
                }
                if getattr(tc, "thought_signature", None):
                    tc_block["thought_signature"] = tc.thought_signature
                assistant_blocks.append(tc_block)
            llm_messages.append({"role": "assistant", "content": assistant_blocks})

            tool_result_blocks: list[dict[str, Any]] = []
            for tc in turn.tool_calls:
                if calls_executed >= MAX_TOOL_CALLS:
                    break
                calls_executed += 1
                res = _run_tool_with_timeout(tc.name, tc.arguments, db, owner_id)
                tool_results.append(res)
                if tc.name not in tool_names_used:
                    tool_names_used.append(tc.name)
                sanitized = sanitize_tool_payload(res)
                tool_result_blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tc.id,
                        "name": tc.name,
                        "content": json.dumps(sanitized),
                    }
                )
            llm_messages.append({"role": "user", "content": tool_result_blocks})

        # Hallucination check on LLM answer
        if tool_results and answer_text:
            is_grounded, unverified = verify_answer_numbers(answer_text, tool_results)
            if not is_grounded:
                retry_prompt = (
                    f"CRITICAL: Your previous response included unverified figures ({unverified}). "
                    "Rewrite your answer using ONLY exact numbers present in the tool results."
                )
                llm_messages.append({"role": "assistant", "content": answer_text})
                llm_messages.append({"role": "user", "content": retry_prompt})
                retry_turn = client.generate(SYSTEM_PROMPT, llm_messages, TOOL_SCHEMAS)
                is_grounded_retry, _ = verify_answer_numbers(retry_turn.text, tool_results)
                if is_grounded_retry and retry_turn.text:
                    answer_text = retry_turn.text
                else:
                    answer_text = _build_templated_summary(tool_results, hinglish=hinglish)
                    status = "partial"

    except LLMUnavailableError as exc:
        logger.warning("Chat LLM unavailable (%s); using deterministic fallback.", exc)
        used_fallback = True
        if settings.GEMINI_API_KEY.strip() or settings.ANTHROPIC_API_KEY.strip():
            # Key was set but API call failed (timeout/429/5xx/invalid key) -> partial notice
            status = "partial"

    if used_fallback or (not answer_text and not tool_results):
        selected, direct_msg = _fallback_select_tools(message, history)
        if direct_msg is not None:
            answer_text = direct_msg
        else:
            for t_name, t_args in selected[:MAX_TOOL_CALLS]:
                res = _run_tool_with_timeout(t_name, t_args, db, owner_id)
                tool_results.append(res)
                if t_name not in tool_names_used:
                    tool_names_used.append(t_name)
            answer_text = _build_templated_summary(tool_results, hinglish=hinglish)
            if status == "partial":
                answer_text = (
                    "*(Live AI explanation is temporarily unavailable, showing verified numbers directly from your data.)*\n\n"
                    + answer_text
                )

    blocks, actions = build_blocks_and_actions(tool_results, prefer_chart=prefer_chart)
    as_of_date = next(
        (str(r["as_of_date"]) for r in tool_results if r.get("as_of_date")),
        None,
    )

    now = utc_now_iso()
    db.add(
        ChatMessage(
            session_db_id=chat_session.id,
            owner_id=owner_id,
            role="user",
            content=message,
            status="ok",
            created_at=now,
        )
    )
    db.add(
        ChatMessage(
            session_db_id=chat_session.id,
            owner_id=owner_id,
            role="assistant",
            content=answer_text,
            blocks_json=json.dumps([b.model_dump() for b in blocks]),
            actions_json=json.dumps([a.model_dump() for a in actions]),
            data_sources_json=json.dumps(tool_names_used),
            as_of_date=as_of_date,
            status=status,
            created_at=now,
        )
    )
    chat_session.updated_at = now
    db.commit()

    return ChatResponse(
        session_id=session_id,
        answer=answer_text,
        blocks=blocks,
        actions=actions,
        data_sources=tool_names_used,
        as_of_date=as_of_date,
        status=status,  # type: ignore[arg-type]
    )
