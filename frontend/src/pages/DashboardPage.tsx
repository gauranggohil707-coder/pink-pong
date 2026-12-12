import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Loader2,
  TrendingDown,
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
import { InvoiceAgeingChart } from "../components/dashboard/InvoiceAgeingChart";
import { KpiCard } from "../components/dashboard/KpiCard";
import { RiskTable } from "../components/dashboard/RiskTable";
import { TopRiskyCustomersCard } from "../components/dashboard/TopRiskyCustomersCard";
import { useAuth } from "../context/AuthContext";
import {
  getDashboardSummary,
  getForecast,
  getInvoiceRisk,
  loadSampleData,
} from "../lib/api";
import { ApiError, getFriendlyErrorMessage } from "../lib/errors";
import { formatDate, formatINR } from "../lib/format";

export function DashboardPage() {
  const [horizon, setHorizon] = useState<HorizonDays>(30);
  const [globalSearch, setGlobalSearch] = useState("");
  const queryClient = useQueryClient();
  const { user } = useAuth();

  useEffect(() => {
    const onSearch = (event: Event) => {
      const detail = (event as CustomEvent<string>).detail ?? "";
      setGlobalSearch(detail);
    };
    window.addEventListener("pinkpong:search", onSearch);
    return () => window.removeEventListener("pinkpong:search", onSearch);
  }, []);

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

  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => getDashboardSummary(),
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
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              Dashboard
            </h1>
            <p className="mt-1 text-sm text-slate-500">
              Real-time cash position, receivables risk, and 90-day liquidity outlook.
            </p>
          </div>
        </div>
        {seedMutation.error && (
          <ErrorBanner message={getFriendlyErrorMessage(seedMutation.error)} />
        )}
        <EmptyState
          icon={<Upload className="h-5 w-5 text-pink-600" aria-hidden="true" />}
          title="No data yet"
          description={
            user?.role === "viewer"
              ? "No business data has been uploaded yet. Ask a business owner to upload CSV files."
              : "Upload your CSV files or load the 100-entry sample dataset to get started."
          }
          action={
            user?.role !== "viewer" ? (
              <div className="flex flex-wrap items-center justify-center gap-3">
                <Link
                  to="/"
                  className="inline-flex items-center gap-2 rounded-lg bg-pink-600 px-4 py-2 text-sm font-semibold text-white hover:bg-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-2"
                >
                  Upload your CSV files
                </Link>
                <button
                  type="button"
                  disabled={seedMutation.isPending}
                  onClick={() => seedMutation.mutate()}
                  className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-2 disabled:opacity-60"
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
  const summary = summaryQuery.data;

  const invoices = invoicesQuery.data ?? [];
  const filteredInvoices = globalSearch.trim()
    ? invoices.filter(
        (inv) =>
          inv.customer.toLowerCase().includes(globalSearch.trim().toLowerCase()) ||
          inv.invoice_id.toLowerCase().includes(globalSearch.trim().toLowerCase())
      )
    : invoices;

  const topError = forecastQuery.error ?? invoicesQuery.error;
  const kpiLoading = summaryQuery.isLoading || forecastQuery.isLoading;

  return (
    <div className="space-y-6">
      {/* Header row */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            Dashboard
          </h1>
          <p className="mt-0.5 text-sm text-slate-500">
            Real-time cash position, receivables risk, and 90-day liquidity outlook.
          </p>
        </div>

        {user?.role === "owner" && (
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 self-start rounded-lg border border-pink-200 bg-pink-50 px-3 py-1.5 text-sm font-semibold text-pink-700 hover:bg-pink-100 focus:outline-none focus:ring-2 focus:ring-pink-600 focus:ring-offset-2 sm:self-auto"
          >
            <Upload className="h-4 w-4" aria-hidden="true" />
            <span>Upload new data</span>
          </Link>
        )}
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
                void summaryQuery.refetch();
              }}
              className="rounded-lg border border-red-300 bg-white px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-50 focus:outline-none focus:ring-2 focus:ring-red-600"
            >
              Try again
            </button>
          }
        />
      )}

      {/* 4 colorful KPI Cards matching reference UI */}
      <section
        aria-label="Key financial metrics"
        className="grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-4"
      >
        {kpiLoading ? (
          <>
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
            <KpiCardSkeleton />
          </>
        ) : (
          <>
            <KpiCard
              label="Current Cash"
              value={formatINR(summary?.current_cash ?? 0)}
              valueTone={(summary?.current_cash ?? 0) < 0 ? "negative" : "default"}
              subtext={
                summary?.last_30d_net !== null && summary?.last_30d_net !== undefined
                  ? `30d net: ${formatINR(summary.last_30d_net)}`
                  : `As of ${summary?.as_of_date ?? "today"}`
              }
              statusTone={
                (summary?.cash_change_pct ?? 0) >= 0 ? "healthy" : "warning"
              }
              statusIcon={
                (summary?.cash_change_pct ?? 0) >= 0 ? (
                  <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <TrendingDown className="h-3.5 w-3.5" aria-hidden="true" />
                )
              }
              statusLabel={
                summary?.cash_change_pct !== null &&
                summary?.cash_change_pct !== undefined
                  ? `${summary.cash_change_pct >= 0 ? "+" : ""}${summary.cash_change_pct}%`
                  : "Live"
              }
            />

            <KpiCard
              label="Expected Collections (30d)"
              value={formatINR(summary?.expected_collections_30d ?? 0)}
              subtext={`Next 30 days · ${summary?.expected_collections_count ?? 0} invoices`}
              statusTone="healthy"
              statusIcon={
                <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
              }
              statusLabel="ML Predicted"
            />

            <KpiCard
              label="Overdue Invoices"
              value={formatINR(summary?.overdue_amount ?? 0)}
              subtext={`${summary?.overdue_count ?? 0} unpaid past due date`}
              statusTone={(summary?.overdue_count ?? 0) > 0 ? "critical" : "healthy"}
              statusIcon={
                (summary?.overdue_count ?? 0) > 0 ? (
                  <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                )
              }
              statusLabel={`${summary?.overdue_count ?? 0} invoices`}
            />

            <KpiCard
              label="Day Zero Date"
              value={
                summary?.day_zero.runs_out_in_window && summary.day_zero.day_zero_date
                  ? formatDate(summary.day_zero.day_zero_date)
                  : "Not within 90 days"
              }
              valueTone={summary?.day_zero.runs_out_in_window ? "negative" : "default"}
              subtext={`Min projected: ${formatINR(summary?.day_zero.min_balance ?? 0)}`}
              statusTone={summary?.day_zero.runs_out_in_window ? "critical" : "healthy"}
              statusIcon={
                summary?.day_zero.runs_out_in_window ? (
                  <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                )
              }
              statusLabel={summary?.day_zero.runs_out_in_window ? "At risk" : "Safe"}
            />
          </>
        )}
      </section>

      {/* Main grid: ForecastChart (wider) + AlertList */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <ForecastChart
            forecast={forecastPoints}
            alerts={alerts}
            isLoading={forecastQuery.isLoading}
            headerRight={<HorizonToggle value={horizon} onChange={setHorizon} />}
          />
        </div>
        <div className="lg:col-span-1">
          <AlertList alerts={alerts} isLoading={forecastQuery.isLoading} />
        </div>
      </div>

      {/* Second row: Top Risky Customers + Colorful Invoice Ageing Chart */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <TopRiskyCustomersCard
          customers={summary?.top_risky_customers ?? []}
          isLoading={summaryQuery.isLoading}
          onSeeAll={() =>
            document
              .getElementById("invoices-section")
              ?.scrollIntoView({ behavior: "smooth" })
          }
        />
        <InvoiceAgeingChart
          buckets={summary?.invoice_ageing ?? []}
          totalReceivables={summary?.total_open_receivables ?? 0}
          isLoading={summaryQuery.isLoading}
        />
      </div>

      {/* Full RiskTable */}
      <div id="invoices-section">
        <RiskTable invoices={filteredInvoices} isLoading={invoicesQuery.isLoading} />
      </div>
    </div>
  );
}
