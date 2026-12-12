import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { formatDate } from "../../lib/format";
import type { Alert } from "../../types";
import { Skeleton } from "../common/Skeleton";

interface AlertListProps {
  alerts: Alert[];
  isLoading?: boolean;
}

export function AlertList({ alerts, isLoading }: AlertListProps) {
  return (
    <section
      aria-labelledby="alerts-heading"
      className="flex h-full flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 id="alerts-heading" className="text-base font-semibold text-slate-900">
          Alerts
        </h2>
        <span className="inline-flex h-6 min-w-[24px] items-center justify-center rounded-full bg-pink-100 px-2 text-xs font-semibold tabular-nums text-pink-700">
          {alerts.length}
        </span>
      </div>

      {isLoading ? (
        <div className="mt-5 space-y-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : alerts.length === 0 ? (
        <div className="mt-5 flex flex-1 flex-col items-center justify-center rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-8 text-center">
          <CheckCircle2
            className="h-8 w-8 text-emerald-600"
            aria-hidden="true"
          />
          <p className="mt-2.5 text-sm font-medium text-emerald-900">
            No cash issues expected in this period.
          </p>
        </div>
      ) : (
        <ul className="mt-4 space-y-3">
          {alerts.map((alert, index) => {
            const isCritical = alert.type === "critical";
            return (
              <li
                key={`${alert.type}-${alert.date}-${index}`}
                className={`rounded-xl border p-3.5 ${
                  isCritical
                    ? "border-red-200 bg-red-50/70"
                    : "border-amber-200 bg-amber-50/70"
                }`}
              >
                <div className="flex items-start gap-2.5">
                  <AlertTriangle
                    className={`mt-0.5 h-4 w-4 shrink-0 ${
                      isCritical ? "text-red-600" : "text-amber-600"
                    }`}
                    aria-hidden="true"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-1">
                      <span
                        className={`text-xs font-semibold ${
                          isCritical ? "text-red-800" : "text-amber-900"
                        }`}
                      >
                        {isCritical ? "Critical balance risk" : "Low balance expected"}
                      </span>
                      <span className="text-[11px] font-medium tabular-nums text-slate-600">
                        {formatDate(alert.date)}
                      </span>
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-slate-700">
                      {alert.message}
                    </p>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
