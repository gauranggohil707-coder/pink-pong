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
      <div>
        <h2 id="alerts-heading" className="text-base font-semibold text-slate-900">
          Cash alerts
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Upcoming dates where balance may dip.
        </p>
      </div>

      {isLoading ? (
        <div className="mt-5 space-y-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : alerts.length === 0 ? (
        <div className="mt-6 flex flex-1 flex-col items-center justify-center rounded-xl border border-green-200 bg-green-50/70 px-4 py-8 text-center">
          <CheckCircle2
            className="h-8 w-8 text-green-600"
            aria-hidden="true"
          />
          <p className="mt-2.5 text-sm font-medium text-green-900">
            No cash issues expected in this period.
          </p>
        </div>
      ) : (
        <ul className="mt-5 space-y-3">
          {alerts.map((alert, index) => {
            const isCritical = alert.type === "critical";
            return (
              <li
                key={`${alert.type}-${alert.date}-${index}`}
                className={`rounded-xl border p-4 ${
                  isCritical
                    ? "border-red-200 bg-red-50/70"
                    : "border-amber-200 bg-amber-50/70"
                }`}
              >
                <div className="flex items-start gap-3">
                  <AlertTriangle
                    className={`mt-0.5 h-5 w-5 shrink-0 ${
                      isCritical ? "text-red-600" : "text-amber-500"
                    }`}
                    aria-hidden="true"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`text-xs font-semibold uppercase tracking-wide ${
                          isCritical ? "text-red-700" : "text-amber-800"
                        }`}
                      >
                        {isCritical ? "Critical" : "Shortfall"}
                      </span>
                      <span className="text-xs font-medium tabular-nums text-slate-600">
                        {formatDate(alert.date)}
                      </span>
                    </div>
                    <p className="mt-1 text-sm text-slate-800">{alert.message}</p>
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
