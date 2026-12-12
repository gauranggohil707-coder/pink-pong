const usdFormatter = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 0,
});

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

function currencyPrefix(currency = "USD"): string {
  const code = currency.toUpperCase();
  if (code === "INR") return "₹";
  if (code === "CAD") return "CA$";
  return "$";
}

/**
 * Format currency amounts cleanly (e.g. $182,000, CA$3,300, −$12,000).
 */
export function formatCurrency(amount: number, currency = "USD"): string {
  const rounded = Math.round(amount);
  const symbol = currencyPrefix(currency);
  if (rounded === 0) {
    return `${symbol}0`;
  }
  const formatted = usdFormatter.format(Math.abs(rounded));
  return rounded < 0 ? `−${symbol}${formatted}` : `${symbol}${formatted}`;
}

/**
 * Format currency compactly for chart axes (e.g. $1.8M, $50K, $15M).
 */
export function formatCurrencyCompact(amount: number, currency = "USD"): string {
  const rounded = Math.round(amount);
  const symbol = currencyPrefix(currency);
  if (rounded === 0) {
    return `${symbol}0`;
  }
  const sign = rounded < 0 ? "−" : "";
  const abs = Math.abs(rounded);

  if (abs >= 1_000_000) {
    return `${sign}${symbol}${Number((abs / 1_000_000).toFixed(1))}M`;
  }
  if (abs >= 1_000) {
    return `${sign}${symbol}${Number((abs / 1_000).toFixed(0))}K`;
  }
  return `${sign}${symbol}${abs}`;
}

/**
 * Backwards-compatible alias defaulting to USD formatting.
 */
export function formatINR(amount: number): string {
  return formatCurrency(amount, "USD");
}

export function formatINRCompact(amount: number): string {
  return formatCurrencyCompact(amount, "USD");
}

/**
 * Format ISO date string (YYYY-MM-DD) as "13 Dec 2026".
 */
export function formatDate(isoDate: string): string {
  const parts = isoDate.slice(0, 10).split("-");
  if (parts.length !== 3) {
    return isoDate;
  }
  const [year, month, day] = parts.map(Number);
  if (!year || !month || !day) {
    return isoDate;
  }
  const utcDate = new Date(Date.UTC(year, month - 1, day));
  return dateFormatter.format(utcDate);
}

/**
 * Format probability (0..1) as rounded percentage string (e.g. "82%").
 */
export function formatPercent(probability: number): string {
  return `${Math.round(probability * 100)}%`;
}
