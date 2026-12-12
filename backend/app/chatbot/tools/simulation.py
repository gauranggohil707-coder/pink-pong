"""What-if scenario simulation engine reusing prediction_service.forecast_cashflow."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chatbot.tools.financial_tools import _as_of_date
from app.chatbot.tools.read_only import read_only_session
from app.database import repository
from app.database.models import Invoice, Prediction
from app.services import prediction_service


def simulate_scenario(
    db: Session,
    owner_id: int,
    sales_change_pct: float = 0.0,
    customer_delay_days: int = 0,
    customer_name: str | None = None,
    one_time_expense: float = 0.0,
    one_time_expense_day: int = 1,
    expense_change_pct: float = 0.0,
    collection_speed_change_days: int = 0,
    horizon_days: int = 30,
) -> dict[str, Any]:
    """Run baseline vs simulated cash-flow forecast using the existing forecasting pipeline."""
    horizon = max(1, min(90, int(horizon_days)))

    if sales_change_pct < -90 or sales_change_pct > 300:
        return {
            "tool_name": "simulate_scenario",
            "data_quality": "missing",
            "needs_clarification": True,
            "clarifying_question": "Sales change percentage must be between -90% and +300%. What percentage change did you mean?",
        }
    if expense_change_pct < -90 or expense_change_pct > 300:
        return {
            "tool_name": "simulate_scenario",
            "data_quality": "missing",
            "needs_clarification": True,
            "clarifying_question": "Expense change percentage must be between -90% and +300%. What percentage did you mean?",
        }
    if one_time_expense < 0:
        return {
            "tool_name": "simulate_scenario",
            "data_quality": "missing",
            "needs_clarification": True,
            "clarifying_question": "One-time purchase or expense amount must be positive. How much is the expense in ₹?",
        }

    with read_only_session(db):
        as_of = _as_of_date(db, owner_id)
        tx_df = repository.get_transactions_df(db, owner_id=owner_id)
        open_rows = db.execute(
            select(Invoice, Prediction)
            .join(Prediction, Invoice.id == Prediction.invoice_db_id)
            .where(Invoice.owner_id == owner_id, Invoice.paid_date.is_(None))
        ).all()

    if tx_df.empty:
        return {
            "tool_name": "simulate_scenario",
            "data_source": "transactions, forecast_points",
            "as_of_date": as_of,
            "date_range": None,
            "data_quality": "missing",
            "note": "No transactions uploaded yet. Upload data before running a what-if simulation.",
        }

    # Build baseline scheduled inflows map
    baseline_inflows: dict[str, float] = {}
    customer_totals: dict[str, float] = {}
    for inv, pred in open_rows:
        pay_key = str(pred.expected_pay_date)
        baseline_inflows[pay_key] = baseline_inflows.get(pay_key, 0.0) + float(inv.amount)
        customer_totals[inv.customer_name] = customer_totals.get(inv.customer_name, 0.0) + float(inv.amount)

    # Resolve target customer if delaying a customer's payment
    target_customer: str | None = None
    if customer_delay_days != 0:
        if customer_name and customer_name.strip().lower() not in {"biggest", "largest", "top"}:
            needle = customer_name.strip().lower()
            matches = [name for name in customer_totals if needle in name.lower()]
            if not matches:
                return {
                    "tool_name": "simulate_scenario",
                    "data_source": "invoices",
                    "as_of_date": as_of,
                    "data_quality": "partial",
                    "needs_clarification": True,
                    "clarifying_question": (
                        f"I couldn't find an unpaid customer matching '{customer_name}'. "
                        "Could you confirm the exact customer name or say 'my biggest customer'?"
                    ),
                }
            target_customer = max(matches, key=lambda n: customer_totals[n])
        elif customer_totals:
            target_customer = max(customer_totals, key=lambda n: customer_totals[n])

    baseline_fc = prediction_service.forecast_cashflow(
        tx_df,
        horizon_days=horizon,
        scheduled_inflows=baseline_inflows or None,
        currency="INR",
    )

    # Apply scenario adjustments to a copy of transactions & scheduled inflows
    sim_tx = tx_df.copy()
    sales_mult = 1.0 + (float(sales_change_pct) / 100.0)
    expense_mult = 1.0 + (float(expense_change_pct) / 100.0)

    # Scale recent 90d inflows/outflows (used by forecast_cashflow's weekday model) while
    # preserving historical ending balance prior to the forecast start!
    if len(sim_tx) > 0:
        sim_tx["inflow"] = sim_tx["inflow"].astype(float)
        sim_tx["outflow"] = sim_tx["outflow"].astype(float)

        # Compute exact current balance before adjusting trailing flow averages
        first_open = sim_tx["opening_balance"].dropna()
        orig_open = float(first_open.iloc[0]) if not first_open.empty else 0.0
        orig_end_bal = orig_open + float((sim_tx["inflow"] - sim_tx["outflow"]).sum())

        sim_tx["inflow"] = sim_tx["inflow"] * sales_mult
        sim_tx["outflow"] = sim_tx["outflow"] * expense_mult
        new_flow_sum = float((sim_tx["inflow"] - sim_tx["outflow"]).sum())

        # Adjust opening_balance so day-0 current balance stays identical to baseline!
        sim_tx["opening_balance"] = None
        sim_tx.loc[sim_tx.index[0], "opening_balance"] = round(orig_end_bal - new_flow_sum, 2)

    sim_inflows: dict[str, float] = {}
    for inv, pred in open_rows:
        pay_dt = datetime.strptime(pred.expected_pay_date[:10], "%Y-%m-%d").date()
        shift_days = int(collection_speed_change_days)
        if target_customer and inv.customer_name == target_customer:
            shift_days += int(customer_delay_days)
        new_pay_key = (pay_dt + timedelta(days=shift_days)).isoformat()
        adjusted_amt = float(inv.amount) * sales_mult
        sim_inflows[new_pay_key] = sim_inflows.get(new_pay_key, 0.0) + adjusted_amt

    sim_fc = prediction_service.forecast_cashflow(
        sim_tx,
        horizon_days=horizon,
        scheduled_inflows=sim_inflows or None,
        currency="INR",
    )

    # Apply one-time expense shock starting from the specified forecast day
    sim_pts = [dict(pt) for pt in sim_fc["forecast"]]
    if one_time_expense > 0 and sim_pts:
        expense_idx = max(0, min(len(sim_pts) - 1, int(one_time_expense_day) - 1))
        for idx in range(expense_idx, len(sim_pts)):
            sim_pts[idx]["predicted_balance"] = round(
                float(sim_pts[idx]["predicted_balance"]) - float(one_time_expense), 0
            )
            sim_pts[idx]["lower"] = round(
                float(sim_pts[idx]["lower"]) - float(one_time_expense), 0
            )
            sim_pts[idx]["upper"] = round(
                float(sim_pts[idx]["upper"]) - float(one_time_expense), 0
            )

    base_pts = baseline_fc["forecast"]
    base_min = min(base_pts, key=lambda p: p["predicted_balance"])
    sim_min = min(sim_pts, key=lambda p: p["predicted_balance"])
    base_neg_days = sum(1 for p in base_pts if float(p["predicted_balance"]) < 0)
    sim_neg_days = sum(1 for p in sim_pts if float(p["predicted_balance"]) < 0)

    assumptions: list[str] = []
    if sales_change_pct != 0:
        assumptions.append(f"Sales & inflows changed by {sales_change_pct:+.1f}%.")
    if expense_change_pct != 0:
        assumptions.append(f"Operating outflows changed by {expense_change_pct:+.1f}%.")
    if customer_delay_days != 0 and target_customer:
        assumptions.append(
            f"Open invoices for {target_customer} delayed by {customer_delay_days} days."
        )
    if collection_speed_change_days != 0:
        assumptions.append(
            f"All open invoice collections shifted by {collection_speed_change_days:+d} days."
        )
    if one_time_expense > 0:
        assumptions.append(
            f"One-time cash purchase of ₹{one_time_expense:,.0f} applied on forecast day {max(1, one_time_expense_day)}."
        )
    if not assumptions:
        assumptions.append("Baseline assumptions unchanged.")

    comparison_series = [
        {
            "date": b["date"],
            "baseline": round(float(b["predicted_balance"]), 2),
            "simulated": round(float(s["predicted_balance"]), 2),
        }
        for b, s in zip(base_pts, sim_pts)
    ]

    base_end = round(float(base_pts[-1]["predicted_balance"]), 2)
    sim_end = round(float(sim_pts[-1]["predicted_balance"]), 2)

    return {
        "tool_name": "simulate_scenario",
        "data_source": "transactions, invoices, predictions, ml.predict.forecast_cashflow",
        "as_of_date": as_of,
        "date_range": {"start": base_pts[0]["date"], "end": base_pts[-1]["date"]},
        "data_quality": "complete",
        "note": None,
        "needs_clarification": False,
        "horizon_days": horizon,
        "target_customer": target_customer,
        "assumptions": assumptions,
        "baseline": {
            "ending_balance": base_end,
            "min_balance": round(float(base_min["predicted_balance"]), 2),
            "min_balance_date": base_min["date"],
            "negative_balance_days": base_neg_days,
        },
        "simulated": {
            "ending_balance": sim_end,
            "min_balance": round(float(sim_min["predicted_balance"]), 2),
            "min_balance_date": sim_min["date"],
            "negative_balance_days": sim_neg_days,
        },
        "delta_ending_balance": round(sim_end - base_end, 2),
        "delta_min_balance": round(
            float(sim_min["predicted_balance"]) - float(base_min["predicted_balance"]), 2
        ),
        "comparison_series": comparison_series,
    }
