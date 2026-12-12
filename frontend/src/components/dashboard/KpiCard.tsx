import type { ReactNode } from "react";

interface KpiCardProps {
  label: string;
  value: string;
  subtext: string;
  valueTone?: "default" | "negative";
  statusIcon?: ReactNode;
  statusLabel?: string;
  statusTone?: "healthy" | "warning" | "critical" | "neutral";
}

const STATUS_BADGE_STYLES: Record<
  NonNullable<KpiCardProps["statusTone"]>,
  string
> = {
  healthy: "bg-green-50 text-green-700 border-green-200",
  warning: "bg-amber-50 text-amber-800 border-amber-200",
  critical: "bg-red-50 text-red-700 border-red-200",
  neutral: "bg-slate-100 text-slate-700 border-slate-200",
};

export function KpiCard({
  label,
  value,
  subtext,
  valueTone = "default",
  statusIcon,
  statusLabel,
  statusTone = "neutral",
}: KpiCardProps) {
  return (
    <div className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-medium text-slate-500">{label}</p>
        {statusLabel && (
          <span
            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_BADGE_STYLES[statusTone]}`}
          >
            {statusIcon}
            <span>{statusLabel}</span>
          </span>
        )}
      </div>

      <p
        className={`mt-3 text-3xl font-semibold tracking-tight tabular-nums ${
          valueTone === "negative" ? "text-red-600" : "text-slate-900"
        }`}
      >
        {value}
      </p>

      <p className="mt-2 text-sm tabular-nums text-slate-500">{subtext}</p>
    </div>
  );
}
