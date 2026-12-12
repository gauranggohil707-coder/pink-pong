import { useState } from "react";
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowUpDown,
  Check,
  Copy,
  Mail,
} from "lucide-react";
import { formatDate, formatINR, formatINRCompact, formatPercent } from "../../lib/format";
import type { Alert, ForecastPoint, UIBlock } from "../../types";

const PIE_COLORS = ["#4f46e5", "#6366f1", "#f59e0b", "#ef4444", "#10b981"];

interface KpiCardItem {
  label: string;
  value: string;
  tone?: "default" | "positive" | "negative" | "warning";
  subtext?: string;
}

interface TableColumn {
  key: string;
  label: string;
  format?: "inr" | "percent";
}

interface ReminderDraft {
  customer: string;
  total_amount: number;
  subject: string;
  body: string;
}

function SortableChatTable({
  title,
  columns,
  rows,
}: {
  title?: string;
  columns: TableColumn[];
  rows: Array<Record<string, unknown>>;
}) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const sortedRows = [...rows].sort((a, b) => {
    if (!sortKey) return 0;
    const av = a[sortKey];
    const bv = b[sortKey];
    if (typeof av === "number" && typeof bv === "number") {
      return sortDir === "asc" ? av - bv : bv - av;
    }
    return sortDir === "asc"
      ? String(av ?? "").localeCompare(String(bv ?? ""))
      : String(bv ?? "").localeCompare(String(av ?? ""));
  });

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      {title && <p className="mb-2 text-xs font-semibold text-slate-800">{title}</p>}
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              {columns.map((col) => (
                <th key={col.key} className="py-1.5 pr-2 font-medium">
                  <button
                    type="button"
                    onClick={() => handleSort(col.key)}
                    className="inline-flex items-center gap-1 hover:text-slate-800 focus:outline-none focus:ring-1 focus:ring-indigo-600"
                  >
                    <span>{col.label}</span>
                    <ArrowUpDown className="h-3 w-3" aria-hidden="true" />
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sortedRows.slice(0, 8).map((row, idx) => (
              <tr key={idx}>
                {columns.map((col) => {
                  const val = row[col.key];
                  let display = String(val ?? "—");
                  if (col.format === "inr" && typeof val === "number") {
                    display = formatINR(val);
                  } else if (col.format === "percent" && typeof val === "number") {
                    display = formatPercent(val);
                  }
                  return (
                    <td
                      key={col.key}
                      className="whitespace-nowrap py-1.5 pr-2 tabular-nums text-slate-700"
                    >
                      {display}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function ReminderDraftCard({ draft }: { draft: ReminderDraft }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    const fullText = `Subject: ${draft.subject}\n\n${draft.body}`;
    try {
      await navigator.clipboard?.writeText(fullText);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5 font-semibold text-slate-900">
          <Mail className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
          <span>{draft.customer}</span>
        </div>
        <button
          type="button"
          onClick={() => void handleCopy()}
          aria-label={`Copy reminder draft for ${draft.customer}`}
          className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-600"
        >
          {copied ? (
            <>
              <Check className="h-3 w-3 text-green-600" aria-hidden="true" />
              <span>Copied</span>
            </>
          ) : (
            <>
              <Copy className="h-3 w-3" aria-hidden="true" />
              <span>Copy</span>
            </>
          )}
        </button>
      </div>
      <p className="mt-1.5 font-medium text-slate-700">{draft.subject}</p>
      <p className="mt-1 whitespace-pre-line text-slate-600">{draft.body}</p>
    </div>
  );
}

export function ChatBlocks({ blocks }: { blocks: UIBlock[] }) {
  if (!blocks || blocks.length === 0) {
    return null;
  }

  return (
    <div className="mt-2.5 space-y-2.5">
      {blocks.map((block, index) => {
        if (block.type === "kpi_cards") {
          const cards = (block.data.cards as KpiCardItem[]) || [];
          return (
            <div key={index} className="grid grid-cols-2 gap-2">
              {cards.map((card, cIdx) => (
                <div
                  key={cIdx}
                  className="rounded-lg border border-slate-200 bg-white p-2.5"
                >
                  <p className="text-[11px] font-medium text-slate-500">
                    {card.label}
                  </p>
                  <p
                    className={`mt-0.5 text-sm font-semibold tabular-nums ${
                      card.tone === "negative"
                        ? "text-red-600"
                        : card.tone === "positive"
                        ? "text-green-700"
                        : card.tone === "warning"
                        ? "text-amber-700"
                        : "text-slate-900"
                    }`}
                  >
                    {card.value}
                  </p>
                  {card.subtext && (
                    <p className="mt-0.5 truncate text-[11px] tabular-nums text-slate-500">
                      {card.subtext}
                    </p>
                  )}
                </div>
              ))}
            </div>
          );
        }

        if (block.type === "warning") {
          const severity = String(block.data.severity || "warning");
          const isCrit = severity === "critical";
          return (
            <div
              key={index}
              role="status"
              className={`flex items-start gap-2 rounded-lg border p-2.5 text-xs ${
                isCrit
                  ? "border-red-200 bg-red-50 text-red-900"
                  : "border-amber-200 bg-amber-50 text-amber-900"
              }`}
            >
              <AlertTriangle
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  isCrit ? "text-red-600" : "text-amber-600"
                }`}
                aria-hidden="true"
              />
              <div>
                {Boolean(block.data.title) && (
                  <p className="font-semibold">{String(block.data.title)}</p>
                )}
                <p className="mt-0.5">{String(block.data.message || "")}</p>
              </div>
            </div>
          );
        }

        if (block.type === "line_chart") {
          const forecast = (block.data.forecast as ForecastPoint[]) || [];
          const alerts = (block.data.alerts as Alert[]) || [];
          const data = forecast.map((p) => ({
            ...p,
            range: [p.lower, p.upper],
            shortDate: p.date.slice(5),
          }));
          const shortfall = alerts.find((a) => a.type === "shortfall");
          const thresholdMatch = shortfall?.message.match(/₹\s*([\d,]+)/);
          const threshold = thresholdMatch
            ? Number(thresholdMatch[1].replace(/,/g, ""))
            : null;

          return (
            <div key={index} className="rounded-lg border border-slate-200 bg-white p-3">
              {Boolean(block.data.title) && (
                <p className="mb-2 text-xs font-semibold text-slate-800">
                  {String(block.data.title)}
                </p>
              )}
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={data}>
                    <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="shortDate" tick={{ fontSize: 10, fill: "#64748b" }} minTickGap={18} />
                    <YAxis
                      tickFormatter={(v: number) => formatINRCompact(v)}
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      width={50}
                    />
                    <Tooltip
                      formatter={(val: unknown) =>
                        typeof val === "number" ? formatINR(val) : String(val)
                      }
                      labelFormatter={(label) => formatDate(String(label))}
                    />
                    <Area
                      type="monotone"
                      dataKey="range"
                      stroke="none"
                      fill="#fbcfe8"
                      fillOpacity={0.55}
                      isAnimationActive={false}
                    />
                    {threshold && (
                      <ReferenceLine y={threshold} stroke="#dc2626" strokeDasharray="4 4" />
                    )}
                    <Line
                      type="monotone"
                      dataKey="predicted_balance"
                      stroke="#db2777"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        }

        if (block.type === "comparison_chart") {
          const series =
            (block.data.series as Array<{
              date: string;
              baseline: number;
              simulated: number;
            }>) || [];
          const data = series.map((s) => ({ ...s, shortDate: s.date.slice(5) }));
          return (
            <div key={index} className="rounded-lg border border-slate-200 bg-white p-3">
              {Boolean(block.data.title) && (
                <p className="mb-2 text-xs font-semibold text-slate-800">
                  {String(block.data.title)}
                </p>
              )}
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data}>
                    <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="shortDate" tick={{ fontSize: 10, fill: "#64748b" }} minTickGap={18} />
                    <YAxis
                      tickFormatter={(v: number) => formatINRCompact(v)}
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      width={50}
                    />
                    <Tooltip
                      formatter={(val: unknown) =>
                        typeof val === "number" ? formatINR(val) : String(val)
                      }
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line
                      type="monotone"
                      dataKey="baseline"
                      name="Baseline"
                      stroke="#94a3b8"
                      strokeDasharray="4 4"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="simulated"
                      name="Simulated"
                      stroke="#db2777"
                      strokeWidth={2}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        }

        if (block.type === "bar_chart") {
          const rows = (block.data.rows as Array<Record<string, unknown>>) || [];
          const xKey = String(block.data.xKey || "label");
          const yKey = String(block.data.yKey || "amount");
          return (
            <div key={index} className="rounded-lg border border-slate-200 bg-white p-3">
              {Boolean(block.data.title) && (
                <p className="mb-2 text-xs font-semibold text-slate-800">
                  {String(block.data.title)}
                </p>
              )}
              <div className="h-40 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={rows}>
                    <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey={xKey} tick={{ fontSize: 10, fill: "#64748b" }} />
                    <YAxis
                      tickFormatter={(v: number) => formatINRCompact(v)}
                      tick={{ fontSize: 10, fill: "#64748b" }}
                      width={50}
                    />
                    <Tooltip
                      formatter={(val: unknown) =>
                        typeof val === "number" ? formatINR(val) : String(val)
                      }
                    />
                    <Bar dataKey={yKey} fill="#db2777" radius={[4, 4, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        }

        if (block.type === "pie_chart") {
          const rows = (block.data.rows as Array<Record<string, unknown>>) || [];
          const xKey = String(block.data.xKey || "bucket");
          const yKey = String(block.data.yKey || "amount");
          return (
            <div key={index} className="rounded-lg border border-slate-200 bg-white p-3">
              {Boolean(block.data.title) && (
                <p className="mb-2 text-xs font-semibold text-slate-800">
                  {String(block.data.title)}
                </p>
              )}
              <div className="h-40 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={rows}
                      dataKey={yKey}
                      nameKey={xKey}
                      cx="50%"
                      cy="50%"
                      outerRadius={58}
                      isAnimationActive={false}
                    >
                      {rows.map((_, i) => (
                        <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(val: unknown) =>
                        typeof val === "number" ? formatINR(val) : String(val)
                      }
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          );
        }

        if (block.type === "table") {
          return (
            <SortableChatTable
              key={index}
              title={block.data.title ? String(block.data.title) : undefined}
              columns={(block.data.columns as TableColumn[]) || []}
              rows={(block.data.rows as Array<Record<string, unknown>>) || []}
            />
          );
        }

        if (block.type === "reminder_drafts") {
          const drafts = (block.data.drafts as ReminderDraft[]) || [];
          return (
            <div key={index} className="space-y-2">
              {drafts.map((d, dIdx) => (
                <ReminderDraftCard key={dIdx} draft={d} />
              ))}
            </div>
          );
        }

        return null;
      })}
    </div>
  );
}
