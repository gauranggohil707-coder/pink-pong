import { useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  FileText,
  Search,
} from "lucide-react";
import { formatCurrency, formatDate } from "../../lib/format";
import type { InvoiceRisk } from "../../types";
import { EmptyState } from "../common/EmptyState";
import { Skeleton } from "../common/Skeleton";
import { RiskPill } from "./RiskPill";

interface RiskTableProps {
  invoices: InvoiceRisk[];
  isLoading?: boolean;
}

type SortKey = "late_probability" | "amount";
type SortDirection = "asc" | "desc";

const PAGE_SIZE = 10;

export function RiskTable({ invoices, isLoading }: RiskTableProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("late_probability");
  const [sortDir, setSortDir] = useState<SortDirection>("desc");
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);

  const handleSortToggle = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((prev) => (prev === "desc" ? "asc" : "desc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  const processedRows = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    const filtered = query
      ? invoices.filter((inv) => inv.customer.toLowerCase().includes(query))
      : invoices;

    return [...filtered].sort((a, b) => {
      const diff = a[sortKey] - b[sortKey];
      return sortDir === "asc" ? diff : -diff;
    });
  }, [invoices, searchQuery, sortKey, sortDir]);

  const visibleRows = processedRows.slice(0, visibleCount);
  const hasMore = processedRows.length > visibleCount;

  const getAriaSort = (key: SortKey): "ascending" | "descending" | "none" => {
    if (sortKey !== key) return "none";
    return sortDir === "asc" ? "ascending" : "descending";
  };

  const renderSortIcon = (key: SortKey) => {
    if (sortKey !== key) {
      return <ArrowUpDown className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />;
    }
    return sortDir === "asc" ? (
      <ArrowUp className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
    ) : (
      <ArrowDown className="h-3.5 w-3.5 text-indigo-600" aria-hidden="true" />
    );
  };

  return (
    <section
      aria-labelledby="risk-table-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2
            id="risk-table-heading"
            className="text-base font-semibold text-slate-900"
          >
            Invoices to watch
          </h2>
          <p className="mt-1 text-sm text-slate-500">
            Unpaid invoices, most likely to be paid late first.
          </p>
        </div>

        <div className="w-full sm:w-64">
          <label
            htmlFor="customer-search"
            className="block text-xs font-medium text-slate-600"
          >
            Search by customer
          </label>
          <div className="relative mt-1">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              aria-hidden="true"
            />
            <input
              id="customer-search"
              type="search"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setVisibleCount(PAGE_SIZE);
              }}
              placeholder="Customer name…"
              className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-9 pr-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-indigo-600 focus:outline-none focus:ring-2 focus:ring-indigo-600/20"
            />
          </div>
        </div>
      </div>

      {isLoading ? (
        <div className="mt-6 space-y-3">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </div>
      ) : invoices.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            icon={<FileText className="h-5 w-5" aria-hidden="true" />}
            title="No unpaid invoices right now."
            description="All uploaded invoices have been marked paid."
          />
        </div>
      ) : processedRows.length === 0 ? (
        <div className="mt-6">
          <EmptyState
            icon={<Search className="h-5 w-5" aria-hidden="true" />}
            title="No matching customers"
            description={`No unpaid invoices found for "${searchQuery}".`}
            action={
              <button
                type="button"
                onClick={() => setSearchQuery("")}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
              >
                Clear search
              </button>
            }
          />
        </div>
      ) : (
        <>
          {/* Mobile sort bar (<768px) */}
          <div className="mt-4 flex items-center gap-2 md:hidden">
            <span className="text-xs font-medium text-slate-500">Sort:</span>
            <button
              type="button"
              onClick={() => handleSortToggle("late_probability")}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            >
              Late risk {renderSortIcon("late_probability")}
            </button>
            <button
              type="button"
              onClick={() => handleSortToggle("amount")}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-600"
            >
              Amount {renderSortIcon("amount")}
            </button>
          </div>

          {/* Mobile stacked cards (<768px) */}
          <div className="mt-3 space-y-3 md:hidden">
            {visibleRows.map((inv) => (
              <article
                key={inv.invoice_id}
                className="rounded-xl border border-slate-200 bg-slate-50/50 p-4"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-xs font-medium text-slate-500">
                      {inv.invoice_id}
                    </p>
                    <p className="mt-0.5 text-sm font-semibold text-slate-900">
                      {inv.customer}
                    </p>
                  </div>
                  <RiskPill probability={inv.late_probability} />
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <p className="text-xs text-slate-500">Amount</p>
                    <p
                      className={`font-semibold tabular-nums ${
                        inv.amount < 0 ? "text-red-600" : "text-slate-900"
                      }`}
                    >
                      {formatCurrency(inv.amount, inv.currency)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-slate-500">Expected pay date</p>
                    <p className="tabular-nums text-slate-700">
                      {formatDate(inv.expected_pay_date)}
                    </p>
                  </div>
                </div>

                <div className="mt-3 border-t border-slate-200 pt-2.5">
                  <p className="text-xs text-slate-500">Suggested action</p>
                  <p className="mt-0.5 text-sm text-slate-700">{inv.suggestion}</p>
                </div>
              </article>
            ))}
          </div>

          {/* Desktop table (>=768px) */}
          <div className="mt-5 hidden overflow-x-auto md:block">
            <table className="w-full border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-slate-200 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <th scope="col" className="py-3 pr-4">
                    Invoice
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Customer
                  </th>
                  <th
                    scope="col"
                    aria-sort={getAriaSort("amount")}
                    className="px-4 py-3 text-right"
                  >
                    <button
                      type="button"
                      onClick={() => handleSortToggle("amount")}
                      className="inline-flex items-center gap-1 rounded font-semibold uppercase tracking-wide text-slate-500 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-600"
                    >
                      <span>Amount</span>
                      {renderSortIcon("amount")}
                    </button>
                  </th>
                  <th
                    scope="col"
                    aria-sort={getAriaSort("late_probability")}
                    className="px-4 py-3"
                  >
                    <button
                      type="button"
                      onClick={() => handleSortToggle("late_probability")}
                      className="inline-flex items-center gap-1 rounded font-semibold uppercase tracking-wide text-slate-500 hover:text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-600"
                    >
                      <span>Late risk</span>
                      {renderSortIcon("late_probability")}
                    </button>
                  </th>
                  <th scope="col" className="px-4 py-3">
                    Expected pay date
                  </th>
                  <th scope="col" className="py-3 pl-4">
                    Suggested action
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {visibleRows.map((inv) => (
                  <tr key={inv.invoice_id} className="hover:bg-slate-50/80">
                    <td className="whitespace-nowrap py-3.5 pr-4 font-medium text-slate-900">
                      {inv.invoice_id}
                    </td>
                    <td className="px-4 py-3.5 text-slate-700">{inv.customer}</td>
                    <td
                      className={`whitespace-nowrap px-4 py-3.5 text-right font-medium tabular-nums ${
                        inv.amount < 0 ? "text-red-600" : "text-slate-900"
                      }`}
                    >
                      {formatCurrency(inv.amount, inv.currency)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5">
                      <RiskPill probability={inv.late_probability} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3.5 tabular-nums text-slate-600">
                      {formatDate(inv.expected_pay_date)}
                    </td>
                    <td className="py-3.5 pl-4 text-slate-700">
                      {inv.suggestion}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {hasMore && (
            <div className="mt-5 flex justify-center">
              <button
                type="button"
                onClick={() => setVisibleCount((prev) => prev + PAGE_SIZE)}
                className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-600 focus:ring-offset-2"
              >
                Show more
              </button>
            </div>
          )}
        </>
      )}
    </section>
  );
}
