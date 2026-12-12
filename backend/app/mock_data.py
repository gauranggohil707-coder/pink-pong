"""Deterministic mock data and mock prediction generators (seed=42)."""

from datetime import date, datetime, timedelta
import math
import random
import pandas as pd


RANDOM_SEED = 42
SHORTFALL_THRESHOLD = 50000.0
CRITICAL_THRESHOLD = 15000.0

CUSTOMER_NAMES = [
    "ABC Traders",
    "Sharma Enterprises",
    "Apex Packaging Pvt Ltd",
    "Kaveri Textiles",
    "Mehta Electricals",
    "Bharat Logistics",
    "Navrang Hardware",
    "Surya Agro Foods",
    "Vardhman Plastics",
    "Deccan Steel Works",
    "Ganga Paper Mills",
    "Lotus Pharma Distributors",
    "Patel Auto Spares",
    "Indus Cold Storage",
    "Narmada Pipes & Fittings",
    "Chauhan Print Pack",
    "Saffron Spices Co",
    "Zenith Bearings",
    "Mahalaxmi Fabrics",
    "Konkan Marine Supplies",
    "Aravalli Ceramics",
    "Kisan Seed Agency",
    "Pragati Engineering",
    "Rathore Transport",
    "Shakti Solar Systems",
    "Bansal Timber Mart",
    "Jain Stationery Hub",
    "Metro Glass & Aluminium",
    "Vikram Industrial Tools",
    "Krishna Dairy Equipments",
    "Oswal Knitwear",
    "Starline Couriers",
    "Hindustan Adhesives",
    "Panchsheel Chemicals",
    "Sagar Packaging",
    "Royal Hospitality Supplies",
    "Triveni Cables",
    "Aarav Electronics",
    "Global Garment Exports",
    "Unity Construction Materials",
]


def _suggestion_for_probability(prob: float) -> str:
    if prob >= 0.7:
        return "Send reminder & call today"
    if prob >= 0.5:
        return "Send gentle reminder"
    return "Monitor until due date"


def generate_seed_invoices(anchor_date: date | None = None) -> pd.DataFrame:
    """Generate 150 realistic SME invoices across 40 customers with mixed paid/unpaid status."""
    rng = random.Random(RANDOM_SEED)
    today = anchor_date or date.today()
    rows: list[dict] = []

    for idx in range(1, 151):
        cust_idx = (idx - 1) % len(CUSTOMER_NAMES)
        customer_id = f"CUST-{cust_idx + 1:03d}"
        customer_name = CUSTOMER_NAMES[cust_idx]

        # Spread invoice dates over the past 120 days
        days_ago = rng.randint(5, 120)
        inv_date = today - timedelta(days=days_ago)
        terms = rng.choice([15, 30, 30, 45, 60])
        due_date = inv_date + timedelta(days=terms)

        # ~56% paid, ~44% unpaid
        is_paid = rng.random() < 0.56 and due_date <= today + timedelta(days=10)
        if is_paid:
            delay = rng.randint(-3, 18)
            paid_dt = min(today, due_date + timedelta(days=delay))
            paid_date = paid_dt.isoformat()
        else:
            paid_date = None

        amount = float(rng.randrange(5000, 250500, 500))
        inv_type = rng.choice(["B2B", "B2B", "B2B", "Retail", "Wholesale"])

        rows.append(
            {
                "invoice_id": f"INV-{1000 + idx}",
                "customer_id": customer_id,
                "customer_name": customer_name,
                "invoice_date": inv_date.isoformat(),
                "due_date": due_date.isoformat(),
                "paid_date": paid_date,
                "amount": amount,
                "currency": "INR",
                "payment_terms_days": terms,
                "type": inv_type,
            }
        )

    return pd.DataFrame(rows)


def generate_seed_transactions(anchor_date: date | None = None, days: int = 365) -> pd.DataFrame:
    """Generate 365 days of historical daily cash inflows and outflows."""
    rng = random.Random(RANDOM_SEED + 1)
    today = anchor_date or date.today()
    start_date = today - timedelta(days=days - 1)
    rows: list[dict] = []
    running_balance = 165000.0

    for i in range(days):
        curr_date = start_date + timedelta(days=i)
        weekday = curr_date.weekday()
        # Slightly lower activity on Sundays
        factor = 0.35 if weekday == 6 else 1.0
        inflow = round(rng.uniform(12000, 58000) * factor, 2)
        outflow = round(rng.uniform(11000, 54000) * factor, 2)

        # Keep balance bounded in a realistic SME range
        if running_balance < 80000:
            inflow += 18000
        elif running_balance > 280000:
            outflow += 16000

        opening = round(running_balance, 2) if i == 0 else None
        running_balance = max(20000.0, running_balance + inflow - outflow)
        rows.append(
            {
                "date": curr_date.isoformat(),
                "inflow": inflow,
                "outflow": outflow,
                "opening_balance": opening,
            }
        )

    return pd.DataFrame(rows)


def mock_predict_invoices(invoices: pd.DataFrame) -> list[dict]:
    """Generate deterministic late-payment risk predictions for each invoice."""
    if invoices.empty:
        return []

    rng = random.Random(RANDOM_SEED + 2)
    results: list[dict] = []

    for _, row in invoices.iterrows():
        invoice_id = str(row["invoice_id"])
        due_str = str(row["due_date"])[:10]
        due_dt = datetime.strptime(due_str, "%Y-%m-%d").date()
        amount = float(row["amount"])
        terms = int(row["payment_terms_days"])

        # Deterministic score influenced by invoice hash, amount, and terms
        seed_offset = sum(ord(c) for c in invoice_id) % 100
        base = 0.12 + (seed_offset / 100.0) * 0.65
        if amount > 150000:
            base += 0.12
        if terms >= 45:
            base += 0.08
        jitter = rng.uniform(-0.12, 0.12)
        prob = round(max(0.05, min(0.95, base + jitter)), 2)

        if prob >= 0.7:
            days_late = rng.randint(10, 25)
        elif prob >= 0.5:
            days_late = rng.randint(4, 12)
        else:
            days_late = rng.randint(0, 3)

        expected_pay = (due_dt + timedelta(days=days_late)).isoformat()
        results.append(
            {
                "invoice_id": invoice_id,
                "late_probability": prob,
                "expected_days_late": days_late,
                "expected_pay_date": expected_pay,
                "suggestion": _suggestion_for_probability(prob),
            }
        )

    return results


def mock_forecast_cashflow(transactions: pd.DataFrame, horizon_days: int = 30) -> dict:
    """Generate deterministic cash-flow forecast and alerts from transactions."""
    rng = random.Random(RANDOM_SEED + 3)

    if not transactions.empty:
        tx = transactions.copy()
        tx["date_parsed"] = pd.to_datetime(tx["date"]).dt.date
        tx = tx.sort_values("date_parsed")
        last_tx_date: date = tx["date_parsed"].iloc[-1]

        first_opening = tx["opening_balance"].dropna()
        starting_balance = float(first_opening.iloc[0]) if not first_opening.empty else 150000.0
        net_series = tx["inflow"].astype(float) - tx["outflow"].astype(float)
        current_balance = max(65000.0, starting_balance + float(net_series.sum()))
        # Normalize very large/small uploaded balances to a clean starting anchor if needed
        if current_balance > 600000:
            current_balance = 165000.0 + (current_balance % 80000)
    else:
        last_tx_date = date.today()
        current_balance = 172000.0

    start_date = max(last_tx_date + timedelta(days=1), date.today() + timedelta(days=1))
    forecast: list[dict] = []
    alerts: list[dict] = []
    shortfall_recorded = False
    critical_recorded = False

    # Construct a smooth trajectory with a realistic mid-month dip (day 16-20)
    # that crosses below ₹50,000, recovers cleanly by day 30 (~₹1,82,000),
    # and continues realistically through day 90.
    for day_idx in range(1, horizon_days + 1):
        curr_date = start_date + timedelta(days=day_idx - 1)

        # Seasonal oscillation + deterministic dip around days 14-21
        cycle = math.sin(day_idx * 0.25) * 18000.0
        dip_center_1 = 17.0
        dip_1 = -116000.0 * math.exp(-((day_idx - dip_center_1) ** 2) / 14.0)

        # Secondary deeper dip around day 52 for 60/90-day views
        dip_center_2 = 52.0
        dip_2 = -195000.0 * math.exp(-((day_idx - dip_center_2) ** 2) / 18.0)

        trend = day_idx * 1400.0
        noise = rng.uniform(-3500.0, 3500.0)
        predicted = round(current_balance + trend + cycle + dip_1 + dip_2 + noise, 0)

        # Confidence band widens gradually over the horizon
        band = round(12000.0 + day_idx * 350.0, 0)
        lower = round(predicted - band, 0)
        upper = round(predicted + band, 0)

        date_str = curr_date.isoformat()
        forecast.append(
            {
                "date": date_str,
                "predicted_balance": predicted,
                "lower": lower,
                "upper": upper,
            }
        )

        if predicted < CRITICAL_THRESHOLD and not critical_recorded:
            alerts.append(
                {
                    "type": "critical",
                    "date": date_str,
                    "message": "Balance critically low — projected below ₹15,000",
                }
            )
            critical_recorded = True
        elif predicted < SHORTFALL_THRESHOLD and not shortfall_recorded:
            alerts.append(
                {
                    "type": "shortfall",
                    "date": date_str,
                    "message": "Balance may drop below ₹50,000",
                }
            )
            shortfall_recorded = True

    # Guarantee at least one shortfall alert in a 30+ day forecast if thresholds were missed
    if horizon_days >= 20 and not shortfall_recorded and len(forecast) >= 16:
        idx = 15
        forecast[idx]["predicted_balance"] = 42000.0
        forecast[idx]["lower"] = 25000.0
        forecast[idx]["upper"] = 59000.0
        alerts.insert(
            0,
            {
                "type": "shortfall",
                "date": forecast[idx]["date"],
                "message": "Balance may drop below ₹50,000",
            },
        )

    return {
        "horizon_days": horizon_days,
        "forecast": forecast,
        "alerts": alerts,
    }
