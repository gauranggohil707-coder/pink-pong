import { formatINR } from "../../lib/format";
import type { RiskyCustomerSummary } from "../../types";
import { Skeleton } from "../common/Skeleton";
import { RiskPill } from "./RiskPill";

interface TopRiskyCustomersCardProps {
  customers: RiskyCustomerSummary[];
  isLoading?: boolean;
  onSeeAll?: () => void;
}

export function TopRiskyCustomersCard({
  customers,
  isLoading,
  onSeeAll,
}: TopRiskyCustomersCardProps) {
  return (
    <section
      id="customers-section"
      aria-labelledby="top-risky-customers-heading"
      className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6"
    >
      <div className="flex items-center justify-between gap-2">
        <h2
          id="top-risky-customers-heading"
          className="text-base font-semibold text-slate-900"
        >
          Top Risky Customers
        </h2>
        {onSeeAll && (
          <button
            type="button"
            onClick={onSeeAll}
            className="text-xs font-semibold text-pink-600 hover:text-pink-700 focus:outline-none focus:ring-2 focus:ring-pink-600"
          >
            See all
          </button>
        )}
      </div>

      {isLoading ? (
        <div className="mt-4 space-y-2.5">
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
          <Skeleton className="h-9 w-full" />
        </div>
      ) : customers.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500">No open customer risk items.</p>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs font-medium text-slate-500">
                <th className="py-2 pr-3">Customer</th>
                <th className="px-3 py-2 text-right">Outstanding</th>
                <th className="px-3 py-2 text-right">Avg Delay</th>
                <th className="py-2 pl-3 text-right">Risk</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {customers.slice(0, 5).map((cust) => (
                <tr key={cust.customer} className="hover:bg-slate-50/70">
                  <td className="max-w-[160px] truncate py-2.5 pr-3 font-medium text-slate-900">
                    {cust.customer}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-slate-700">
                    {formatINR(cust.open_amount)}
                  </td>
                  <td className="whitespace-nowrap px-3 py-2.5 text-right tabular-nums text-slate-600">
                    {cust.avg_expected_days_late > 0
                      ? `+${Math.round(cust.avg_expected_days_late)} days`
                      : "0 days"}
                  </td>
                  <td className="whitespace-nowrap py-2.5 pl-3 text-right">
                    <RiskPill probability={cust.max_late_probability} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
