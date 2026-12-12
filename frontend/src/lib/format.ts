const inrFormatter = new Intl.NumberFormat("en-IN", {
  maximumFractionDigits: 0,
});

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

/**
 * Format currency using Indian numbering system (e.g. ₹1,82,000, −₹12,000).
 */
export function formatINR(amount: number): string {
  const rounded = Math.round(amount);
  if (rounded === 0) {
    return "₹0";
  }
  const formatted = inrFormatter.format(Math.abs(rounded));
  return rounded < 0 ? `−₹${formatted}` : `₹${formatted}`;
}

/**
 * Format currency compactly for chart axes (e.g. ₹1.8L, ₹50K, ₹2.5Cr).
 */
export function formatINRCompact(amount: number): string {
  const rounded = Math.round(amount);
  if (rounded === 0) {
    return "₹0";
  }
  const sign = rounded < 0 ? "−" : "";
  const abs = Math.abs(rounded);

  if (abs >= 10_000_000) {
    return `${sign}₹${Number((abs / 10_000_000).toFixed(1))}Cr`;
  }
  if (abs >= 100_000) {
    return `${sign}₹${Number((abs / 100_000).toFixed(1))}L`;
  }
  if (abs >= 1_000) {
    return `${sign}₹${Number((abs / 1_000).toFixed(0))}K`;
  }
  return `${sign}₹${abs}`;
}

export function formatCurrency(amount: number): string {
  return formatINR(amount);
}

export function formatCurrencyCompact(amount: number): string {
  return formatINRCompact(amount);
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
