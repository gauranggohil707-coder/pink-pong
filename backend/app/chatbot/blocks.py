"""Deterministic UI block and quick-action builder from verified tool results."""

from __future__ import annotations

from typing import Any
from app.chatbot.schemas import ChatAction, UIBlock


def _format_inr(amount: float) -> str:
    rounded = round(amount)
    if rounded == 0:
        return "₹0"
    abs_val = abs(rounded)
    s = str(abs_val)
    if len(s) > 3:
        last3 = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        formatted = ",".join(groups) + "," + last3
    else:
        formatted = s
    return f"−₹{formatted}" if rounded < 0 else f"₹{formatted}"


def build_blocks_and_actions(
    tool_results: list[dict[str, Any]],
    prefer_chart: bool = False,
) -> tuple[list[UIBlock], list[ChatAction]]:
    """Construct structured UI blocks and quick actions strictly from tool outputs."""
    blocks: list[UIBlock] = []
    actions_map: dict[str, ChatAction] = {}

    def add_action(action_id: str, label: str) -> None:
        if action_id not in actions_map:
            actions_map[action_id] = ChatAction(id=action_id, label=label)

    for res in tool_results:
        tool = res.get("tool_name")
        quality = res.get("data_quality")

        if quality == "missing" and res.get("note"):
            blocks.append(
                UIBlock(
                    type="warning",
                    data={"severity": "warning", "title": "Data unavailable", "message": res["note"]},
                )
            )
            continue

        if tool == "get_cash_position" and res.get("current_balance") is not None:
            cards = [
                {
                    "label": "Current Cash Balance",
                    "value": _format_inr(res["current_balance"]),
                    "tone": "negative" if res["current_balance"] < 0 else "default",
                    "subtext": f"As of {res['as_of_date']}",
                },
                {
                    "label": "Last 30d Inflows",
                    "value": _format_inr(res["last_30d_inflows"]),
                    "tone": "positive",
                    "subtext": "Cash received",
                },
                {
                    "label": "Last 30d Outflows",
                    "value": _format_inr(res["last_30d_outflows"]),
                    "tone": "default",
                    "subtext": f"Net: {_format_inr(res['last_30d_net'])}",
                },
            ]
            blocks.append(UIBlock(type="kpi_cards", data={"cards": cards}))
            add_action("view_forecast", "View Cash Flow Forecast")
            add_action("run_simulation", "Run What-If Simulation")

        elif tool == "get_cashflow_forecast" and res.get("forecast"):
            blocks.append(
                UIBlock(
                    type="kpi_cards",
                    data={
                        "cards": [
                            {
                                "label": f"Ending Balance ({res['horizon_days']}d)",
                                "value": _format_inr(res["ending_balance"]),
                                "tone": "negative" if res["ending_balance"] < 0 else "default",
                                "subtext": f"{_format_inr(res['ending_lower'])} – {_format_inr(res['ending_upper'])}",
                            },
                            {
                                "label": "Minimum Projected",
                                "value": _format_inr(res["min_balance"]),
                                "tone": "warning" if res["min_balance"] < 50000 else "default",
                                "subtext": f"On {res['min_balance_date']}",
                            },
                        ]
                    },
                )
            )
            blocks.append(
                UIBlock(
                    type="line_chart",
                    data={
                        "title": f"{res['horizon_days']}-Day Cash Flow Forecast",
                        "forecast": res["forecast"],
                        "alerts": res.get("alerts", []),
                    },
                )
            )
            add_action("view_forecast", "View Cash Flow Forecast")
            add_action("generate_report", "Generate Financial Report")

        elif tool == "get_risky_customers" and res.get("customers"):
            rows = res["customers"]
            blocks.append(
                UIBlock(
                    type="table",
                    data={
                        "title": "Customers by Late Payment Risk",
                        "columns": [
                            {"key": "customer", "label": "Customer"},
                            {"key": "open_invoices", "label": "Open Invoices"},
                            {"key": "at_risk_amount", "label": "At-Risk Amount", "format": "inr"},
                            {"key": "max_late_probability", "label": "Late Risk", "format": "percent"},
                            {"key": "suggestion", "label": "Suggested Action"},
                        ],
                        "rows": rows,
                    },
                )
            )
            if prefer_chart:
                blocks.append(
                    UIBlock(
                        type="bar_chart",
                        data={
                            "title": "At-Risk Receivables by Customer",
                            "xKey": "customer",
                            "yKey": "at_risk_amount",
                            "rows": rows[:8],
                        },
                    )
                )
            add_action("view_risky_customers", "View Risky Customers")

        elif tool == "get_overdue_invoices":
            blocks.append(
                UIBlock(
                    type="kpi_cards",
                    data={
                        "cards": [
                            {
                                "label": "Overdue Invoices",
                                "value": str(res.get("overdue_count", 0)),
                                "tone": "warning" if res.get("overdue_count", 0) > 0 else "positive",
                                "subtext": f"As of {res['as_of_date']}",
                            },
                            {
                                "label": "Total Overdue Amount",
                                "value": _format_inr(res.get("total_overdue_amount", 0.0)),
                                "tone": "warning" if res.get("total_overdue_amount", 0) > 0 else "positive",
                                "subtext": "Unpaid past due date",
                            },
                        ]
                    },
                )
            )
            buckets = res.get("aging_buckets") or {}
            bucket_rows = [
                {"bucket": k, "amount": v["amount"], "count": v["count"]}
                for k, v in buckets.items()
                if v.get("count", 0) > 0
            ]
            if bucket_rows:
                blocks.append(
                    UIBlock(
                        type="pie_chart" if prefer_chart else "bar_chart",
                        data={
                            "title": "Overdue Aging Breakdown",
                            "xKey": "bucket",
                            "yKey": "amount",
                            "rows": bucket_rows,
                        },
                    )
                )
            if res.get("invoices"):
                blocks.append(
                    UIBlock(
                        type="table",
                        data={
                            "title": "Top Overdue Invoices",
                            "columns": [
                                {"key": "invoice_id", "label": "Invoice"},
                                {"key": "customer", "label": "Customer"},
                                {"key": "amount", "label": "Amount", "format": "inr"},
                                {"key": "days_overdue", "label": "Days Overdue"},
                                {"key": "due_date", "label": "Due Date"},
                            ],
                            "rows": res["invoices"][:10],
                        },
                    )
                )
            add_action("view_overdue_invoices", "View Overdue Invoices")

        elif tool == "get_outstanding_invoices":
            blocks.append(
                UIBlock(
                    type="kpi_cards",
                    data={
                        "cards": [
                            {
                                "label": "Open Invoices",
                                "value": str(res.get("open_count", 0)),
                                "tone": "default",
                                "subtext": f"Total: {_format_inr(res.get('total_open_amount', 0))}",
                            },
                            {
                                "label": "At-Risk (>50%)",
                                "value": str(res.get("at_risk_count", 0)),
                                "tone": "warning" if res.get("at_risk_count", 0) > 0 else "positive",
                                "subtext": _format_inr(res.get("at_risk_amount", 0)),
                            },
                        ]
                    },
                )
            )
            if res.get("invoices"):
                blocks.append(
                    UIBlock(
                        type="table",
                        data={
                            "title": "Largest Open Invoices",
                            "columns": [
                                {"key": "invoice_id", "label": "Invoice"},
                                {"key": "customer", "label": "Customer"},
                                {"key": "amount", "label": "Amount", "format": "inr"},
                                {"key": "due_date", "label": "Due Date"},
                                {"key": "expected_pay_date", "label": "Expected Pay"},
                            ],
                            "rows": res["invoices"][:10],
                        },
                    )
                )
            add_action("view_risky_customers", "View Risky Customers")

        elif tool == "get_expected_collections":
            blocks.append(
                UIBlock(
                    type="kpi_cards",
                    data={
                        "cards": [
                            {
                                "label": f"Expected Collections ({res['horizon_days']}d)",
                                "value": _format_inr(res.get("total_expected_amount", 0)),
                                "tone": "positive",
                                "subtext": f"{res.get('invoice_count', 0)} invoices",
                            },
                            {
                                "label": "Past-Due Expected",
                                "value": _format_inr(res.get("overdue_predicted_amount", 0)),
                                "tone": "warning" if res.get("overdue_predicted_count", 0) > 0 else "default",
                                "subtext": f"{res.get('overdue_predicted_count', 0)} overdue invoices",
                            },
                        ]
                    },
                )
            )
            if res.get("weekly_breakdown"):
                blocks.append(
                    UIBlock(
                        type="bar_chart",
                        data={
                            "title": "Expected Collections by Week",
                            "xKey": "period",
                            "yKey": "amount",
                            "rows": res["weekly_breakdown"],
                        },
                    )
                )

        elif tool == "get_expense_breakdown":
            if res.get("note"):
                blocks.append(
                    UIBlock(
                        type="warning",
                        data={
                            "severity": "warning",
                            "title": "Partial Expense Data",
                            "message": res["note"],
                        },
                    )
                )
            if res.get("total_outflows") is not None:
                blocks.append(
                    UIBlock(
                        type="kpi_cards",
                        data={
                            "cards": [
                                {
                                    "label": f"Total Outflows ({res['period_days']}d)",
                                    "value": _format_inr(res["total_outflows"]),
                                    "tone": "default",
                                    "subtext": f"Avg/day: {_format_inr(res['avg_daily_outflow'])}",
                                }
                            ]
                        },
                    )
                )
            if res.get("weekly_outflows"):
                blocks.append(
                    UIBlock(
                        type="bar_chart",
                        data={
                            "title": "Weekly Cash Outflows",
                            "xKey": "label",
                            "yKey": "outflow",
                            "rows": res["weekly_outflows"],
                        },
                    )
                )

        elif tool == "explain_cashflow_change" and res.get("current_net") is not None:
            blocks.append(
                UIBlock(
                    type="kpi_cards",
                    data={
                        "cards": [
                            {
                                "label": "Current Period Net",
                                "value": _format_inr(res["current_net"]),
                                "tone": "negative" if res["current_net"] < 0 else "positive",
                                "subtext": f"In: {_format_inr(res['current_inflows'])}",
                            },
                            {
                                "label": "Net Change vs Prior",
                                "value": _format_inr(res.get("net_delta", 0)),
                                "tone": "negative" if res.get("net_delta", 0) < 0 else "positive",
                                "subtext": f"Outflow delta: {_format_inr(res.get('outflow_delta', 0))}",
                            },
                        ]
                    },
                )
            )
            add_action("view_overdue_invoices", "View Overdue Invoices")

        elif tool == "get_financial_alerts":
            for al in res.get("alerts", []):
                blocks.append(
                    UIBlock(
                        type="warning",
                        data={
                            "severity": al["type"],
                            "title": f"{al['type'].capitalize()} on {al['date']}",
                            "message": al["message"],
                        },
                    )
                )
            for flag in res.get("risk_flags", []):
                blocks.append(
                    UIBlock(
                        type="warning",
                        data={
                            "severity": flag["severity"],
                            "title": flag["title"],
                            "message": (
                                f"Exposure: {_format_inr(flag['amount'])}"
                                if flag.get("amount", 0) > 0
                                else flag["title"]
                            ),
                        },
                    )
                )
            add_action("view_forecast", "View Cash Flow Forecast")
            add_action("view_risky_customers", "View Risky Customers")

        elif tool == "simulate_scenario" and not res.get("needs_clarification") and res.get("comparison_series"):
            sim = res["simulated"]
            base = res["baseline"]
            blocks.append(
                UIBlock(
                    type="kpi_cards",
                    data={
                        "cards": [
                            {
                                "label": "Baseline Ending Balance",
                                "value": _format_inr(base["ending_balance"]),
                                "tone": "default",
                                "subtext": f"Min: {_format_inr(base['min_balance'])}",
                            },
                            {
                                "label": "Simulated Ending Balance",
                                "value": _format_inr(sim["ending_balance"]),
                                "tone": "negative" if sim["ending_balance"] < 0 else "default",
                                "subtext": f"Impact: {_format_inr(res['delta_ending_balance'])}",
                            },
                            {
                                "label": "Simulated Min Balance",
                                "value": _format_inr(sim["min_balance"]),
                                "tone": "warning" if sim["min_balance"] < 50000 else "default",
                                "subtext": f"Neg days: {sim['negative_balance_days']}",
                            },
                        ]
                    },
                )
            )
            blocks.append(
                UIBlock(
                    type="comparison_chart",
                    data={
                        "title": f"Baseline vs Simulated ({res['horizon_days']}d)",
                        "series": res["comparison_series"],
                    },
                )
            )
            add_action("run_simulation", "Run What-If Simulation")
            add_action("generate_report", "Generate Financial Report")

        elif tool == "get_day_zero_date":
            if res.get("runs_out_in_window"):
                blocks.append(
                    UIBlock(
                        type="warning",
                        data={
                            "severity": "critical",
                            "title": f"Day Zero Alert: {res['day_zero_date']}",
                            "message": f"At the current rate, cash runs out on {res['day_zero_date']} ({res['days_until_zero']} days).",
                        },
                    )
                )
            else:
                blocks.append(
                    UIBlock(
                        type="kpi_cards",
                        data={
                            "cards": [
                                {
                                    "label": "Day Zero Status",
                                    "value": "Safe (90d)",
                                    "tone": "positive",
                                    "subtext": f"Lowest projected: {_format_inr(res.get('min_balance', 0))} on {res.get('min_balance_date', '')}",
                                }
                            ]
                        },
                    )
                )

        elif tool == "get_reminder_draft_data" and res.get("drafts"):
            drafts_payload = []
            for cust in res["drafts"]:
                inv_lines = ", ".join(
                    f"{inv['invoice_id']} ({_format_inr(inv['amount'])}, due {inv['due_date']})"
                    for inv in cust["invoices"]
                )
                subject = f"Payment Reminder: Outstanding Invoices ({_format_inr(cust['total_amount'])})"
                body = (
                    f"Dear {cust['customer']} Team,\n\n"
                    f"We hope you are doing well. This is a friendly reminder regarding your outstanding balance of "
                    f"{_format_inr(cust['total_amount'])} across the following invoice(s): {inv_lines}.\n\n"
                    f"Could you please share an updated payment date at your earliest convenience?\n\n"
                    f"Thank you for your continued business."
                )
                drafts_payload.append(
                    {
                        "customer": cust["customer"],
                        "total_amount": cust["total_amount"],
                        "subject": subject,
                        "body": body,
                        "invoices": cust["invoices"],
                    }
                )
            blocks.append(
                UIBlock(
                    type="reminder_drafts",
                    data={"drafts": drafts_payload},
                )
            )
            add_action("view_overdue_invoices", "View Overdue Invoices")

    return blocks, list(actions_map.values())
