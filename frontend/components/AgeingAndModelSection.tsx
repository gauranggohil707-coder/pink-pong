import React, { useState } from 'react';
import { Award, Download, FileSpreadsheet, FileText } from 'lucide-react';
import type { AgeingReportData, Currency, ModelEvaluation } from '../types/api';
import { formatMoney, getRiskTextColor } from '../utils/format';

interface AgeingAndModelSectionProps {
  ageing: AgeingReportData;
  evaluations: ModelEvaluation[];
  bestModelName: string;
  onDownloadReport: (format: 'excel' | 'pdf') => Promise<void>;
}

export const AgeingAndModelSection: React.FC<AgeingAndModelSectionProps> = ({
  ageing,
  evaluations,
  bestModelName,
  onDownloadReport,
}) => {
  const [customerCurrency, setCustomerCurrency] = useState<Currency | 'ALL'>('ALL');
  const [downloading, setDownloading] = useState<'excel' | 'pdf' | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleDownload = async (format: 'excel' | 'pdf') => {
    setDownloading(format);
    setError(null);
    try {
      await onDownloadReport(format);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report download failed.');
    } finally {
      setDownloading(null);
    }
  };

  const filteredCustomers =
    customerCurrency === 'ALL'
      ? ageing.customerBalances
      : ageing.customerBalances.filter((c) => c.currency === customerCurrency);

  return (
    <section aria-label="Ageing Report and ML Model Performance" className="space-y-8">
      {/* Ageing Report Header + Download Actions */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="p-6 border-b border-slate-200 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Accounts Receivable Ageing Report
            </h2>
            <p className="text-xs text-slate-500 mt-0.5 font-mono tabular-nums">
              As of {ageing.referenceDate} · Generated {ageing.generatedAt.slice(0, 10)} · Separate
              USD &amp; CAD summaries
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={downloading !== null}
              onClick={() => void handleDownload('excel')}
              className="h-9 px-4 inline-flex items-center gap-1.5 text-xs font-semibold text-white bg-teal-700 rounded-lg hover:bg-teal-800 disabled:opacity-50 transition-colors cursor-pointer whitespace-nowrap"
            >
              <FileSpreadsheet className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{downloading === 'excel' ? 'Generating Excel...' : 'Download Excel (.xlsx)'}</span>
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
            </button>

            <button
              type="button"
              disabled={downloading !== null}
              onClick={() => void handleDownload('pdf')}
              className="h-9 px-4 inline-flex items-center gap-1.5 text-xs font-semibold text-slate-900 bg-white border border-slate-300 rounded-lg hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer whitespace-nowrap"
            >
              <FileText className="w-3.5 h-3.5" aria-hidden="true" />
              <span>{downloading === 'pdf' ? 'Generating PDF...' : 'Download PDF (.pdf)'}</span>
              <Download className="w-3.5 h-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>

        {error && (
          <div className="mx-6 mt-4 p-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg">
            {error}
          </div>
        )}

        {/* Ageing Bucket Table (USD & CAD side-by-side) */}
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-600">
                <th className="py-3 px-6">Ageing Bucket</th>
                <th className="py-3 px-4 text-right">USD Invoices</th>
                <th className="py-3 px-4 text-right">USD Balance</th>
                <th className="py-3 px-4 text-right">USD Share</th>
                <th className="py-3 px-4 text-right">CAD Invoices</th>
                <th className="py-3 px-6 text-right">CAD Balance</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs font-mono tabular-nums">
              {ageing.buckets.map((b) => {
                const usdPct =
                  ageing.usdTotals.totalAmount > 0
                    ? (b.usdAmount / ageing.usdTotals.totalAmount) * 100
                    : 0;
                const isSevere = b.bucket === '61-90' || b.bucket === '90+';
                return (
                  <tr key={b.bucket} className="hover:bg-slate-50/70">
                    <td
                      className={`py-3 px-6 font-sans font-semibold ${
                        isSevere ? 'text-red-700' : 'text-slate-900'
                      }`}
                    >
                      {b.bucket === 'Current' ? 'Current (Not Due)' : `${b.bucket} Days Overdue`}
                    </td>
                    <td className="py-3 px-4 text-right text-slate-700">
                      {b.usdCount.toLocaleString()}
                    </td>
                    <td className="py-3 px-4 text-right font-semibold text-slate-900">
                      {formatMoney(b.usdAmount, 'USD')}
                    </td>
                    <td className="py-3 px-4 text-right text-slate-600">{usdPct.toFixed(1)}%</td>
                    <td className="py-3 px-4 text-right text-slate-700">
                      {b.cadCount.toLocaleString()}
                    </td>
                    <td className="py-3 px-6 text-right font-semibold text-slate-900">
                      {formatMoney(b.cadAmount, 'CAD')}
                    </td>
                  </tr>
                );
              })}
              <tr className="bg-slate-100/80 font-bold text-slate-900 border-t border-slate-300">
                <td className="py-3.5 px-6 font-sans">Total Pending Receivables</td>
                <td className="py-3.5 px-4 text-right">
                  {ageing.usdTotals.invoiceCount.toLocaleString()}
                </td>
                <td className="py-3.5 px-4 text-right">
                  {formatMoney(ageing.usdTotals.totalAmount, 'USD')}
                </td>
                <td className="py-3.5 px-4 text-right">100.0%</td>
                <td className="py-3.5 px-4 text-right">
                  {ageing.cadTotals.invoiceCount.toLocaleString()}
                </td>
                <td className="py-3.5 px-6 text-right">
                  {formatMoney(ageing.cadTotals.totalAmount, 'CAD')}
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        {/* Customer-Wise Ageing Balances */}
        <div className="p-6 border-t border-slate-200 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <h3 className="text-sm font-bold text-slate-900">
              Customer-Wise Balances (Top {Math.min(20, filteredCustomers.length)})
            </h3>
            <div className="inline-flex items-center gap-1 p-1 bg-slate-100 rounded-lg self-start sm:self-auto">
              {(['ALL', 'USD', 'CAD'] as const).map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setCustomerCurrency(c)}
                  className={`px-3 py-1 text-xs font-medium rounded-md cursor-pointer ${
                    customerCurrency === c
                      ? 'bg-white text-slate-900 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {c === 'ALL' ? 'All' : c}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-lg">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-600">
                  <th className="py-2.5 px-4">Customer</th>
                  <th className="py-2.5 px-3">Curr</th>
                  <th className="py-2.5 px-3 text-right">Total Balance</th>
                  <th className="py-2.5 px-3 text-right">Current</th>
                  <th className="py-2.5 px-3 text-right">1–30d</th>
                  <th className="py-2.5 px-3 text-right">31–60d</th>
                  <th className="py-2.5 px-3 text-right">61–90d</th>
                  <th className="py-2.5 px-3 text-right">90+d</th>
                  <th className="py-2.5 px-4 text-right">Avg Risk</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs font-mono tabular-nums">
                {filteredCustomers.slice(0, 20).map((c) => (
                  <tr key={`${c.customerId}-${c.currency}`} className="hover:bg-slate-50/70">
                    <td className="py-2.5 px-4 font-sans font-medium text-slate-900 max-w-[190px] truncate">
                      {c.customerName}
                    </td>
                    <td className="py-2.5 px-3 text-slate-600">{c.currency}</td>
                    <td className="py-2.5 px-3 text-right font-semibold text-slate-900">
                      {formatMoney(c.totalBalance, c.currency)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-700">
                      {formatMoney(c.current, c.currency)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-700">
                      {formatMoney(c.days1to30, c.currency)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-700">
                      {formatMoney(c.days31to60, c.currency)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-slate-700">
                      {formatMoney(c.days61to90, c.currency)}
                    </td>
                    <td className="py-2.5 px-3 text-right text-red-700">
                      {formatMoney(c.days90Plus, c.currency)}
                    </td>
                    <td
                      className={`py-2.5 px-4 text-right font-semibold ${getRiskTextColor(
                        c.highestRiskCategory
                      )}`}
                    >
                      {c.avgRiskScore.toFixed(1)}% {c.highestRiskCategory}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* ML Classifier Comparison Table */}
      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <div className="p-6 border-b border-slate-200 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              ML Payment Delay Classifier Comparison
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Trained on stratified 80/20 split of closed historical invoices; winning model saved
              to <code className="font-mono text-slate-700">ml/saved_models/best_model.json</code>
            </p>
          </div>
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-teal-800">
            <Award className="w-4 h-4 text-teal-700" aria-hidden="true" />
            <span>Active Model: {bestModelName}</span>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-600">
                <th className="py-3 px-6">Classifier</th>
                <th className="py-3 px-4 text-right">Accuracy</th>
                <th className="py-3 px-4 text-right">Precision</th>
                <th className="py-3 px-4 text-right">Recall</th>
                <th className="py-3 px-4 text-right">F1 Score</th>
                <th className="py-3 px-4 text-right">ROC-AUC</th>
                <th className="py-3 px-6 text-right">Test Split</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 text-xs font-mono tabular-nums">
              {evaluations.map((m) => (
                <tr
                  key={m.modelName}
                  className={m.isBest ? 'bg-teal-50/40 font-semibold' : 'hover:bg-slate-50/70'}
                >
                  <td className="py-3 px-6 font-sans text-slate-900">
                    {m.modelName}
                    {m.isBest && (
                      <span className="ml-2 text-teal-700 text-[11px] font-semibold">
                        · Best Model
                      </span>
                    )}
                  </td>
                  <td className="py-3 px-4 text-right text-slate-800">
                    {(m.accuracy * 100).toFixed(2)}%
                  </td>
                  <td className="py-3 px-4 text-right text-slate-800">
                    {(m.precision * 100).toFixed(2)}%
                  </td>
                  <td className="py-3 px-4 text-right text-slate-800">
                    {(m.recall * 100).toFixed(2)}%
                  </td>
                  <td className="py-3 px-4 text-right text-slate-800">
                    {(m.f1 * 100).toFixed(2)}%
                  </td>
                  <td className="py-3 px-4 text-right text-teal-800 font-bold">
                    {(m.rocAuc * 100).toFixed(2)}%
                  </td>
                  <td className="py-3 px-6 text-right text-slate-500">
                    {m.testSamples.toLocaleString()} inv · {m.trainingTimeMs}ms
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
};
