import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  Upload,
} from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { KpiCardSkeleton } from "../components/common/Skeleton";
import { AlertList } from "../components/dashboard/AlertList";
import { ForecastChart } from "../components/dashboard/ForecastChart";
import {
  HorizonToggle,
  type HorizonDays,
} from "../components/dashboard/HorizonToggle";
import { KpiCard } from "../components/dashboard/KpiCard";
import { RiskTable } from "../components/dashboard/RiskTable";
import { useAuth } from "../context/AuthContext";
import { getForecast, getInvoiceRisk, loadSampleData } from "../lib/api";
import { ApiError, getFriendlyErrorMessage } from "../lib/errors";
import { formatDate, formatINR } from "../lib/format";

export function DashboardPage() {
  const [horizon, setHorizon] = useState<HorizonDays>(30);
  const queryClient = useQueryClient();
  const { user } = useAuth();

  const forecastQuery = useQuery({
    queryKey: ["forecast", horizon],
    queryFn: () => getForecast(horizon),
    retry: 1,
  });

  const invoicesQuery = useQuery({
    queryKey: ["invoices-risk"],
    queryFn: () => getInvoiceRisk(10000),
    retry: 1,
  });

  const seedMutation = useMutation({
    mutationFn: () => loadSampleData(),
    onSuccess: async () => {
      await queryClient.invalidateQueries();
    },
  });

  const is404 =
    (forecastQuery.error instanceof ApiError &&
      forecastQuery.error.status === 404) ||
    (invoicesQuery.error instanceof ApiError &&
      invoicesQuery.error.status === 404);

  if (is404) {
    return (
      <div className="space-y-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Cash flow overview
          </h1>
        </div>
        {seedMutation.error && (
          <ErrorBanner message={getFriendlyErrorMessage(seedMutation.error)} />
        )}
        <EmptyState
          icon={<Upload className="h-5 w-5" aria-hidden="true" />}
          title="No data yet"
          description={
            user?.role === "viewer"
              ? "No business data has been uploaded yet. Ask a business owner to upload CSV files."
              : "No data yet. Upload your files or load the sample business dataset to get started."
          }
          action={
            user?.role !== "viewer" ? (
              <div className="flex flex-wrap items-center justify-center gap-3">
                <Link
                  to="/"
                  className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
                >
                  Upload your CSV files
                </Link>
                <button
                  type="button"
                  disabled={seedMutation.isPending}
                  onClick={() => seedMutation.mutate()}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2 disabled:opacity-60"
                >
                  {seedMutation.isPending ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Loading sample…</span>
                    </>
                  ) : (
                    <span>Load sample business data</span>
                  )}
                </button>
              </div>
            ) : undefined
          }
        />
      </div>
    );
  }

  const forecastPoints = forecastQuery.data?.forecast ?? [];
  const alerts = forecastQuery.data?.alerts ?? [];
  const lastPoint =
    forecastPoints.length > 0
      ? forecastPoints[forecastPoints.length - 1]
      : null;

  const invoices = invoicesQuery.data ?? [];
  const highRiskInvoices = invoices.filter((inv) => inv.late_probability > 0.5);
  const atRiskTotalAmount = highRiskInvoices.reduce(
    (sum, inv) => sum + inv.amount,
    0
  );

  const primaryShortfallAlert = alerts.find(
    (a) => a.type === "critical" || a.type === "shortfall"
  );
  const thresholdMatch = primaryShortfallAlert?.message.match(/(?:\$|₹)\s*([\d,]+)/);
  const bufferThreshold = thresholdMatch ? Number(thresholdMatch[1].replace(/,/g, "")) : 50000;
  const isLowBuffer = lastPoint ? lastPoint.predicted_balance < bufferThreshold : false;

  const topError = forecastQuery.error ?? invoicesQuery.error;

  return (
    <div className="space-y-6">
      {/* Header row */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Cash flow overview
          </h1>
        </div>

        <div className="flex flex-wrap items-center gap-3 sm:justify-end">
          <HorizonToggle value={horizon} onChange={setHorizon} />
          {user?.role === "owner" && (
            <Link
              to="/"
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium text-indigo-600 hover:bg-indigo-50 hover:text-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
            >
              <Upload className="h-4 w-4" aria-hidden="true" />
              <span>Upload new data</span>
            </Link>
          )}
        </div>
      </div>

      {topError && (
        <ErrorBanner
          message={getFriendlyErrorMessage(topError)}
          action={
            <button
              type="button"
              onClick={() => {
                void forecastQuery.refetch();
                void invoicesQuery.refetch();
              }}
              className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-600"
            >
              Try again
            </button>
          }
        />
      )}

      {/* KPI row */}
      <section
        aria-label="Key financial metrics"
        className="grid grid-cols-1 gap-6 md:grid-cols-3"
      >
        {forecastQuery.isLoading ? (
          <KpiCardSkeleton />
        ) : lastPoint ? (
          <KpiCard
            label={`Balance in ${horizon} days`}
            value={formatINR(lastPoint.predicted_balance)}
            valueTone={lastPoint.predicted_balance < 0 ? "negative" : "default"}
            subtext={`${formatINR(lastPoint.lower)} – ${formatINR(lastPoint.upper)}`}
            statusTone={isLowBuffer ? "warning" : "healthy"}
            statusIcon={
              isLowBuffer ? (
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              )
            }
            statusLabel={
              isLowBuffer ? "Low buffer" : "Healthy"
            }
          />
        ) : (
          <KpiCard
            label={`Balance in ${horizon} days`}
            value="—"
            subtext="No forecast points available"
          />
        )}

        {invoicesQuery.isLoading ? (
          <KpiCardSkeleton />
        ) : (
          <KpiCard
            label="Invoices at risk"
            value={String(highRiskInvoices.length)}
            subtext={`${formatINR(atRiskTotalAmount)} total across late invoices`}
            statusTone={highRiskInvoices.length > 0 ? "warning" : "healthy"}
            statusIcon={
              highRiskInvoices.length > 0 ? (
                <Clock className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
              )
            }
            statusLabel={
              highRiskInvoices.length > 0 ? "Needs follow-up" : "On track"
            }
          />
        )}

        {forecastQuery.isLoading ? (
          <KpiCardSkeleton />
        ) : primaryShortfallAlert ? (
          <KpiCard
            label="Upcoming shortfall"
            value={formatDate(primaryShortfallAlert.date)}
            subtext={primaryShortfallAlert.message}
            statusTone={
              primaryShortfallAlert.type === "critical" ? "critical" : "warning"
            }
            statusIcon={
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
            }
            statusLabel={
              primaryShortfallAlert.type === "critical"
                ? "Critical"
                : "Shortfall"
            }
          />
        ) : (
          <KpiCard
            label="Upcoming shortfall"
            value="None expected"
            subtext={`No dips below threshold in next ${horizon} days`}
            statusTone="healthy"
            statusIcon={
              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            }
            statusLabel="Healthy"
          />
        )}
      </section>

      {/* Main grid: ForecastChart (wider) + AlertList */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <ForecastChart
            forecast={forecastPoints}
            alerts={alerts}
            isLoading={forecastQuery.isLoading}
          />
        </div>
        <div className="lg:col-span-1">
          <AlertList alerts={alerts} isLoading={forecastQuery.isLoading} />
        </div>
      </div>

      {/* RiskTable */}
      <RiskTable invoices={invoices} isLoading={invoicesQuery.isLoading} />
    </div>
  );
}
