import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { LineChart } from "lucide-react";
import { formatCurrency, formatCurrencyCompact, formatDate } from "../../lib/format";
import type { Alert, ForecastPoint } from "../../types";
import { EmptyState } from "../common/EmptyState";
import { ChartCardSkeleton } from "../common/Skeleton";

interface ForecastChartProps {
  forecast: ForecastPoint[];
  alerts: Alert[];
  isLoading?: boolean;
}

interface ChartDatum extends ForecastPoint {
  range: [number, number];
  shortDate: string;
}

function extractShortfallThreshold(alerts: Alert[]): number | null {
  const shortfallAlert = alerts.find((a) => a.type === "shortfall");
  if (!shortfallAlert) {
    return null;
  }
  const match = shortfallAlert.message.match(/(?:\$|₹)\s*([\d,]+)/);
  if (!match) {
    return null;
  }
  const parsed = Number(match[1].replace(/,/g, ""));
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

function formatShortAxisDate(isoDate: string): string {
  const formatted = formatDate(isoDate);
  const parts = formatted.split(" ");
  return parts.length >= 2 ? `${parts[0]} ${parts[1]}` : formatted;
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: Array<{ payload: ChartDatum }>;
}

function CustomForecastTooltip({ active, payload }: CustomTooltipProps) {
  if (!active || !payload || payload.length === 0) {
    return null;
  }
  const point = payload[0].payload;
  const isNegative = point.predicted_balance < 0;

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3.5 text-sm shadow-md">
      <p className="font-semibold text-slate-900">{formatDate(point.date)}</p>
      <div className="mt-2 space-y-1">
        <p className="flex items-center justify-between gap-4">
          <span className="text-slate-500">Predicted balance</span>
          <span
            className={`font-semibold tabular-nums ${
              isNegative ? "text-red-600" : "text-indigo-700"
            }`}
          >
            {formatCurrency(point.predicted_balance)}
          </span>
        </p>
        <p className="flex items-center justify-between gap-4">
          <span className="text-slate-500">Range</span>
          <span className="tabular-nums text-slate-700">
            {formatCurrency(point.lower)} – {formatCurrency(point.upper)}
          </span>
        </p>
      </div>
    </div>
  );
}

export function ForecastChart({
  forecast,
  alerts,
  isLoading,
}: ForecastChartProps) {
  if (isLoading) {
    return <ChartCardSkeleton />;
  }

  if (forecast.length === 0) {
    return (
      <EmptyState
        icon={<LineChart className="h-5 w-5" aria-hidden="true" />}
        title="No forecast data yet"
        description="Upload your transactions CSV to generate a cash-flow projection."
      />
    );
  }

  const chartData: ChartDatum[] = forecast.map((point) => ({
    ...point,
    range: [point.lower, point.upper],
    shortDate: formatShortAxisDate(point.date),
  }));

  const shortfallThreshold = extractShortfallThreshold(alerts);

  return (
    <section
      aria-labelledby="forecast-chart-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h2
            id="forecast-chart-heading"
            className="text-base font-semibold text-slate-900"
          >
            Projected cash balance
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Daily expected balance with confidence band.
          </p>
        </div>
        <div className="flex items-center gap-4 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-0.5 w-4 bg-indigo-600" aria-hidden="true" />
            Predicted
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-2.5 w-4 rounded-sm bg-indigo-100"
              aria-hidden="true"
            />
            Range
          </span>
        </div>
      </div>

      <div className="mt-5 h-72 w-full sm:h-80">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chartData}
            margin={{ top: 10, right: 12, left: 4, bottom: 0 }}
          >
            <CartesianGrid stroke="#e2e8f0" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="shortDate"
              tick={{ fontSize: 12, fill: "#64748b" }}
              tickLine={false}
              axisLine={{ stroke: "#e2e8f0" }}
              minTickGap={28}
            />
            <YAxis
              tickFormatter={(val: number) => formatCurrencyCompact(val)}
              tick={{ fontSize: 12, fill: "#64748b" }}
              tickLine={false}
              axisLine={false}
              width={64}
            />
            <Tooltip content={<CustomForecastTooltip />} />
            <Area
              type="monotone"
              dataKey="range"
              stroke="none"
              fill="#e0e7ff"
              fillOpacity={0.6}
              isAnimationActive={false}
            />
            {shortfallThreshold !== null && (
              <ReferenceLine
                y={shortfallThreshold}
                stroke="#dc2626"
                strokeDasharray="4 4"
                label={{
                  value: `Shortfall (${formatCurrencyCompact(shortfallThreshold)})`,
                  position: "insideTopRight",
                  fill: "#dc2626",
                  fontSize: 11,
                }}
              />
            )}
            <Line
              type="monotone"
              dataKey="predicted_balance"
              stroke="#4f46e5"
              strokeWidth={2.5}
              dot={false}
              activeDot={{ r: 5, fill: "#4f46e5", stroke: "#ffffff", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
