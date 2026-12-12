import type { ReactNode } from "react";
import { CheckCircle2, ShieldCheck, TrendingUp } from "lucide-react";

interface AuthLayoutProps {
  title: string;
  subtitle: string;
  children: ReactNode;
}

export function AuthLayout({ title, subtitle, children }: AuthLayoutProps) {
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 lg:grid lg:grid-cols-2">
      {/* Left Brand Panel */}
      <aside className="hidden flex-col justify-between border-r border-slate-200 bg-white px-12 py-12 lg:flex">
        <div>
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-pink-600 text-white shadow-sm">
              <TrendingUp className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <p className="text-lg font-semibold tracking-tight text-slate-900">
                Cash-Flow Agent
              </p>
              <p className="text-xs font-medium text-slate-500">
                SME Cash Flow &amp; Receivables
              </p>
            </div>
          </div>

          <div className="mt-14 max-w-md">
            <h2 className="text-3xl font-semibold tracking-tight text-slate-900">
              Know your cash flow before surprises hit.
            </h2>
            <p className="mt-3 text-base leading-relaxed text-slate-600">
              Forecast 30 to 90 days of receivables, spot late-paying invoices
              with ML predictions, and ask Cash-Flow Agent AI CFO about your numbers.
            </p>

            <ul className="mt-8 space-y-4 text-sm text-slate-700">
              <li className="flex items-start gap-3">
                <CheckCircle2
                  className="mt-0.5 h-5 w-5 shrink-0 text-pink-600"
                  aria-hidden="true"
                />
                <span>
                  LightGBM invoice payment-delay predictions calibrated for B2B receivables.
                </span>
              </li>
              <li className="flex items-start gap-3">
                <CheckCircle2
                  className="mt-0.5 h-5 w-5 shrink-0 text-pink-600"
                  aria-hidden="true"
                />
                <span>
                  Shortfall &amp; Day-Zero alerts in ₹ with Indian numbering format.
                </span>
              </li>
              <li className="flex items-start gap-3">
                <ShieldCheck
                  className="mt-0.5 h-5 w-5 shrink-0 text-pink-600"
                  aria-hidden="true"
                />
                <span>
                  Isolated workspace per business with httpOnly cookie sessions.
                </span>
              </li>
            </ul>
          </div>
        </div>

        <p className="text-xs text-slate-400">
          Cash-Flow Agent Financial Forecasting · Built for SME Owners
        </p>
      </aside>

      {/* Right Form Column */}
      <main className="flex min-h-screen flex-col items-center justify-center px-4 py-10 sm:px-6 lg:px-12">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-pink-600 text-white">
              <TrendingUp className="h-4 w-4" aria-hidden="true" />
            </span>
            <div>
              <p className="text-base font-semibold text-slate-900">Cash-Flow Agent</p>
              <p className="text-xs text-slate-500">SME Cash Flow &amp; Receivables</p>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
              {title}
            </h1>
            <p className="mt-1.5 text-sm text-slate-500">{subtitle}</p>
            <div className="mt-6">{children}</div>
          </div>
        </div>
      </main>
    </div>
  );
}
