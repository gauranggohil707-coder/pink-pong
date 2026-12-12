import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatINR, formatINRCompact } from "../../lib/format";
import type { AgeingBucket } from "../../types";
import { Skeleton } from "../common/Skeleton";

interface InvoiceAgeingChartProps {
  buckets: AgeingBucket[];
  totalReceivables: number;
  isLoading?: boolean;
}

const BUCKET_COLORS: Record<string, string> = {
  "0-30d": "#16a34a",
  "31-60d": "#db2777",
  "61-90d": "#f59e0b",
  "90+d": "#dc2626",
};

export function InvoiceAgeingChart({
  buckets,
  totalReceivables,
  isLoading,
}: InvoiceAgeingChartProps) {
  const olderAmount = buckets
    .filter((b) => b.bucket === "61-90d" || b.bucket === "90+d")
    .reduce((sum, b) => sum + b.amount, 0);

  return (
    <section
      aria-labelledby="ageing-heading"
      className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id="ageing-heading" className="text-base font-semibold text-slate-900">
            Invoice Ageing
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Receivables grouped by days past invoice date
          </p>
        </div>
        <span className="text-sm font-semibold tabular-nums text-slate-900">
          Total: {formatINR(totalReceivables)}
        </span>
      </div>

      {isLoading ? (
        <div className="mt-5">
          <Skeleton className="h-48 w-full" />
        </div>
      ) : (
        <>
          <div className="mt-4 h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={buckets}
                margin={{ top: 22, right: 8, left: 0, bottom: 0 }}
              >
                <CartesianGrid stroke="#f1f5f9" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="bucket"
                  tick={{ fontSize: 12, fill: "#475569" }}
                  tickLine={false}
                  axisLine={{ stroke: "#e2e8f0" }}
                />
                <YAxis hide />
                <Tooltip
                  formatter={(val: unknown) =>
                    typeof val === "number" ? formatINR(val) : String(val)
                  }
                />
                <Bar
                  dataKey="amount"
                  radius={[8, 8, 0, 0]}
                  maxBarSize={48}
                  isAnimationActive={false}
                >
                  {buckets.map((b) => (
                    <Cell
                      key={b.bucket}
                      fill={BUCKET_COLORS[b.bucket] || "#db2777"}
                    />
                  ))}
                  <LabelList
                    dataKey="amount"
                    position="top"
                    formatter={(val: unknown) =>
                      typeof val === "number" ? formatINRCompact(val) : ""
                    }
                    style={{ fontSize: 11, fontWeight: 600, fill: "#334155" }}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          <p className="mt-3 border-t border-slate-100 pt-2.5 text-xs text-slate-500">
            <span className="font-semibold tabular-nums text-slate-700">
              {formatINR(olderAmount)}
            </span>{" "}
            in 61+ days buckets requires follow-up this week.
          </p>
        </>
      )}
    </section>
  );
}
