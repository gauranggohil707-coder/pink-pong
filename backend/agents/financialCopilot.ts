import {
  computeAgeingReport,
  computeCurrencyForecast,
  computeDashboardSummary,
  evaluateReminderPolicy,
} from '../../ml/analytics.js';
import type { Currency, RiskCategory, ScoredInvoice } from '../../ml/types.js';
import type { ReminderRecord, StoredDatasetMeta } from '../db/database.js';
import { GEMINI_MODEL, getGeminiClient, withGeminiTimeout } from './geminiClient.js';

export interface CopilotTable {
  title: string;
  columns: string[];
  rows: Array<Array<string | number>>;
}

export interface CopilotChart {
  title: string;
  type: 'bar' | 'line' | 'pie';
  xKey: string;
  yKeys: Array<{ key: string; label: string; color: string }>;
  currency?: string;
  data: Array<Record<string, string | number>>;
}

export interface CopilotResponse {
  answer: string;
  table: CopilotTable | null;
  chart: CopilotChart | null;
  dataScopeNote: string;
}

function fmtMoney(amount: number, currency: Currency): string {
  return `${currency} ${amount.toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function fmtCompact(amount: number): number {
  return Math.round(amount * 100) / 100;
}

/**
 * Deterministically computes real tables, charts, and exact verified facts from SQLite + ML predictions
 * for the user's question, then uses Gemini to compose an executive prose answer strictly bound
 * to those verified numbers (preventing any fabricated figures).
 */
export async function answerFinancialCopilotQuestion(params: {
  question: string;
  meta: StoredDatasetMeta;
  invoices: ScoredInvoice[];
  reminders: ReminderRecord[];
}): Promise<CopilotResponse> {
  const { question, meta, invoices, reminders } = params;
  const q = question.toLowerCase();

  const dashboard = computeDashboardSummary(invoices, meta.referenceDate);
  const forecastUSD = computeCurrencyForecast(
    invoices,
    'USD',
    meta.referenceDate,
    meta.summary.hasExpenseData,
    meta.summary.hasCashBalanceData
  );
  const forecastCAD = computeCurrencyForecast(
    invoices,
    'CAD',
    meta.referenceDate,
    meta.summary.hasExpenseData,
    meta.summary.hasCashBalanceData
  );
  const ageing = computeAgeingReport(invoices, meta.referenceDate);
  const open = invoices.filter((i) => i.isOpen);

  // Detect optional currency filter in user question
  const wantsOnlyCAD = /\bcad\b|\bcanadian\b/.test(q) && !/\busd\b|\bu\.s\.\b/.test(q);
  const wantsOnlyUSD = /\busd\b|\bu\.s\.\b|\bus dollar/.test(q) && !/\bcad\b|\bcanadian\b/.test(q);
  const currencyFilter: Currency | null = wantsOnlyCAD ? 'CAD' : wantsOnlyUSD ? 'USD' : null;
  const scopedOpen = currencyFilter ? open.filter((i) => i.currency === currencyFilter) : open;

  let table: CopilotTable | null = null;
  let chart: CopilotChart | null = null;
  const verifiedFacts: Record<string, unknown> = {
    dataset: meta.fileName,
    referenceDate: meta.referenceDate,
    bestModel: meta.bestModelName,
    receivablesOnlyScope: !meta.summary.hasExpenseData && !meta.summary.hasCashBalanceData,
    totalPendingInvoices: dashboard.pendingInvoicesCount,
    outstandingUSD: dashboard.outstandingUSD,
    outstandingCAD: dashboard.outstandingCAD,
    highRiskCount: dashboard.highRiskInvoicesCount,
    mediumRiskCount: dashboard.mediumRiskInvoicesCount,
    lowRiskCount: dashboard.lowRiskInvoicesCount,
    nextMonthLabel: dashboard.nextMonthLabel,
    nextMonthForecastUSD: dashboard.nextMonthForecastUSD,
    nextMonthForecastCAD: dashboard.nextMonthForecastCAD,
    overdueInvoicesCount: dashboard.overdueInvoicesCount,
    overdueAmountUSD: dashboard.overdueAmountUSD,
    overdueAmountCAD: dashboard.overdueAmountCAD,
  };

  // Intent routing to extract exact structured tables & charts from real data
  if (/(reminder|follow[\s-]?up|chase|notify|contact|schedule)/.test(q)) {
    const sentIds = new Set(
      reminders.filter((r) => r.status === 'sent').map((r) => r.invoiceId)
    );
    const needAction = scopedOpen
      .map((inv) => ({ inv, policy: evaluateReminderPolicy(inv, meta.referenceDate) }))
      .filter((x) => x.policy.shouldSchedule && !sentIds.has(x.inv.invoiceId))
      .sort((a, b) => b.inv.riskScore - a.inv.riskScore || b.inv.totalOpenAmount - a.inv.totalOpenAmount);

    const highNeed = needAction.filter((x) => x.inv.riskCategory === 'High');
    const medNeed = needAction.filter((x) => x.inv.riskCategory === 'Medium');
    const top12 = needAction.slice(0, 12);

    table = {
      title: 'Priority Invoices Requiring Payment Reminders',
      columns: ['Customer', 'Invoice ID', 'Amount', 'Risk', 'Due Date', 'Send Window'],
      rows: top12.map(({ inv, policy }) => [
        inv.customerName,
        inv.invoiceId,
        fmtMoney(inv.totalOpenAmount, inv.currency),
        `${inv.riskCategory} (${inv.riskScore.toFixed(1)}%)`,
        inv.dueDate,
        policy.urgency === 'Immediate' ? `Immediate (${policy.daysBeforeDue}d rule)` : policy.scheduledDate || '',
      ]),
    };

    chart = {
      title: 'Invoices Needing Reminders by Risk Policy',
      type: 'bar',
      xKey: 'tier',
      yKeys: [{ key: 'count', label: 'Invoices', color: '#0D9488' }],
      data: [
        { tier: 'High Risk (10d)', count: highNeed.length },
        { tier: 'Medium Risk (5d)', count: medNeed.length },
        {
          tier: 'Low Risk (Monitor)',
          count: scopedOpen.filter((i) => i.riskCategory === 'Low').length,
        },
      ],
    };

    verifiedFacts.reminderSummary = {
      totalRequiringReminders: needAction.length,
      highRiskNeeding10DayReminder: highNeed.length,
      mediumRiskNeeding5DayReminder: medNeed.length,
      alreadySentCount: sentIds.size,
      topPriorityInvoices: top12.slice(0, 5).map((x) => ({
        customer: x.inv.customerName,
        invoiceId: x.inv.invoiceId,
        amount: fmtMoney(x.inv.totalOpenAmount, x.inv.currency),
        riskScore: x.inv.riskScore,
        dueDate: x.inv.dueDate,
      })),
    };
  } else if (/(overdue|past due|ageing|aging|bucket|90\+|late)/.test(q)) {
    const overdue = scopedOpen
      .filter((i) => i.daysOverdue > 0)
      .sort((a, b) => b.daysOverdue - a.daysOverdue || b.totalOpenAmount - a.totalOpenAmount);

    table = {
      title: 'Top Overdue Invoices (As of ' + meta.referenceDate + ')',
      columns: ['Customer', 'Invoice ID', 'Amount', 'Due Date', 'Days Overdue', 'Risk Score'],
      rows: overdue.slice(0, 12).map((inv) => [
        inv.customerName,
        inv.invoiceId,
        fmtMoney(inv.totalOpenAmount, inv.currency),
        inv.dueDate,
        `${inv.daysOverdue}d (${inv.ageingBucket})`,
        `${inv.riskScore.toFixed(1)}% (${inv.riskCategory})`,
      ]),
    };

    chart = {
      title: `Ageing Bucket Distribution (${currencyFilter ?? 'USD'})`,
      type: 'bar',
      xKey: 'bucket',
      yKeys: [
        {
          key: 'amount',
          label: `${currencyFilter ?? 'USD'} Balance`,
          color: '#0F172A',
        },
      ],
      currency: currencyFilter ?? 'USD',
      data: ageing.buckets.map((b) => ({
        bucket: b.bucket,
        amount: currencyFilter === 'CAD' ? b.cadAmount : b.usdAmount,
      })),
    };

    verifiedFacts.ageingSummary = {
      overdueCount: overdue.length,
      usdBuckets: ageing.usdTotals,
      cadBuckets: ageing.cadTotals,
      topOverdue: overdue.slice(0, 5).map((i) => ({
        customer: i.customerName,
        invoiceId: i.invoiceId,
        amount: fmtMoney(i.totalOpenAmount, i.currency),
        daysOverdue: i.daysOverdue,
      })),
    };
  } else if (/(liquidity|shortage|shortfall|cash crunch|gap)/.test(q)) {
    const targetForecast = currencyFilter === 'CAD' ? forecastCAD : forecastUSD;
    const combinedRisks = [
      ...forecastUSD.liquidityRiskMonths.map((r) => ({ ...r, currency: 'USD' as Currency })),
      ...forecastCAD.liquidityRiskMonths.map((r) => ({ ...r, currency: 'CAD' as Currency })),
    ];

    table = {
      title: 'Liquidity Shortage & Collection Delay Risk Months (Receivables Only)',
      columns: ['Currency', 'Month', 'Due-Date Expected', 'ML Predicted', 'Delay Shortfall'],
      rows: combinedRisks.slice(0, 12).map((r) => [
        r.currency,
        r.label,
        fmtMoney(r.expected, r.currency),
        fmtMoney(r.predicted, r.currency),
        fmtMoney(r.shortfall, r.currency),
      ]),
    };

    const recentMonths = targetForecast.monthly.slice(-6);
    chart = {
      title: `${targetForecast.currency} Expected vs ML-Predicted Collections`,
      type: 'bar',
      xKey: 'label',
      yKeys: [
        { key: 'expected', label: 'Expected (Due Date)', color: '#94A3B8' },
        { key: 'predicted', label: 'ML Predicted', color: '#0D9488' },
      ],
      currency: targetForecast.currency,
      data: recentMonths.map((m) => ({
        label: m.label,
        expected: m.expectedCollections,
        predicted: m.predictedCollections,
      })),
    };

    verifiedFacts.liquidityAnalysis = {
      scopeWarning: forecastUSD.receivablesOnlyNotice,
      usdLiquidityRiskMonths: forecastUSD.liquidityRiskMonths,
      cadLiquidityRiskMonths: forecastCAD.liquidityRiskMonths,
    };
  } else if (/(demand|peak|lowest|highest|season|month)/.test(q) && !/(next[\s-]?month)/.test(q)) {
    const targetForecast = currencyFilter === 'CAD' ? forecastCAD : forecastUSD;
    const sortedDemand = [...targetForecast.monthly]
      .filter((m) => m.invoiceDemandCount > 0)
      .sort((a, b) => b.invoiceDemandAmount - a.invoiceDemandAmount);

    table = {
      title: 'Peak vs Lowest Invoice Demand Months (USD & CAD)',
      columns: ['Currency', 'Metric', 'Month', 'Invoice Volume', 'Invoice Count'],
      rows: [
        ...(forecastUSD.peakDemandMonth
          ? [
              [
                'USD',
                'Highest Demand',
                forecastUSD.peakDemandMonth.label,
                fmtMoney(forecastUSD.peakDemandMonth.amount, 'USD'),
                forecastUSD.peakDemandMonth.count,
              ],
            ]
          : []),
        ...(forecastUSD.lowestDemandMonth
          ? [
              [
                'USD',
                'Lowest Demand',
                forecastUSD.lowestDemandMonth.label,
                fmtMoney(forecastUSD.lowestDemandMonth.amount, 'USD'),
                forecastUSD.lowestDemandMonth.count,
              ],
            ]
          : []),
        ...(forecastCAD.peakDemandMonth
          ? [
              [
                'CAD',
                'Highest Demand',
                forecastCAD.peakDemandMonth.label,
                fmtMoney(forecastCAD.peakDemandMonth.amount, 'CAD'),
                forecastCAD.peakDemandMonth.count,
              ],
            ]
          : []),
        ...(forecastCAD.lowestDemandMonth
          ? [
              [
                'CAD',
                'Lowest Demand',
                forecastCAD.lowestDemandMonth.label,
                fmtMoney(forecastCAD.lowestDemandMonth.amount, 'CAD'),
                forecastCAD.lowestDemandMonth.count,
              ],
            ]
          : []),
      ],
    };

    chart = {
      title: `Monthly Invoice Demand (${targetForecast.currency})`,
      type: 'line',
      xKey: 'label',
      yKeys: [{ key: 'demand', label: `${targetForecast.currency} Demand`, color: '#0F172A' }],
      currency: targetForecast.currency,
      data: targetForecast.monthly.slice(-12).map((m) => ({
        label: m.label,
        demand: m.invoiceDemandAmount,
      })),
    };

    verifiedFacts.demandMetrics = {
      usdPeak: forecastUSD.peakDemandMonth,
      usdLow: forecastUSD.lowestDemandMonth,
      cadPeak: forecastCAD.peakDemandMonth,
      cadLow: forecastCAD.lowestDemandMonth,
      topMonthsUSD: sortedDemand.slice(0, 3).map((m) => ({
        month: m.label,
        amount: m.invoiceDemandAmount,
        count: m.invoiceDemandCount,
      })),
    };
  } else if (/(next[\s-]?month|forecast|collection|predict)/.test(q)) {
    const nextMonthUSD = forecastUSD.monthly.find((m) => m.month === dashboard.nextMonthKey);
    const nextMonthCAD = forecastCAD.monthly.find((m) => m.month === dashboard.nextMonthKey);

    table = {
      title: `Next-Month Collections Forecast (${dashboard.nextMonthLabel})`,
      columns: ['Currency', 'Contractual Expected', 'ML Predicted Collection', 'Historical Monthly Avg'],
      rows: [
        [
          'USD',
          fmtMoney(nextMonthUSD?.expectedCollections ?? 0, 'USD'),
          fmtMoney(nextMonthUSD?.predictedCollections ?? 0, 'USD'),
          fmtMoney(forecastUSD.avgMonthlyHistorical, 'USD'),
        ],
        [
          'CAD',
          fmtMoney(nextMonthCAD?.expectedCollections ?? 0, 'CAD'),
          fmtMoney(nextMonthCAD?.predictedCollections ?? 0, 'CAD'),
          fmtMoney(forecastCAD.avgMonthlyHistorical, 'CAD'),
        ],
      ],
    };

    const target = currencyFilter === 'CAD' ? forecastCAD : forecastUSD;
    chart = {
      title: `${target.currency} Historical vs Predicted Collections`,
      type: 'line',
      xKey: 'label',
      yKeys: [
        { key: 'historical', label: 'Historical', color: '#0F172A' },
        { key: 'expected', label: 'Due-Date Expected', color: '#94A3B8' },
        { key: 'predicted', label: 'ML Predicted', color: '#0D9488' },
      ],
      currency: target.currency,
      data: target.monthly.slice(-9).map((m) => ({
        label: m.label,
        historical: m.historicalCollections,
        expected: m.expectedCollections,
        predicted: m.predictedCollections,
      })),
    };

    verifiedFacts.nextMonthDetail = {
      nextMonthLabel: dashboard.nextMonthLabel,
      usdExpected: nextMonthUSD?.expectedCollections ?? 0,
      usdPredicted: nextMonthUSD?.predictedCollections ?? 0,
      cadExpected: nextMonthCAD?.expectedCollections ?? 0,
      cadPredicted: nextMonthCAD?.predictedCollections ?? 0,
      scopeWarning: forecastUSD.receivablesOnlyNotice,
    };
  } else if (/(high|medium|low)[\s-]?risk|risky|customer/.test(q)) {
    let targetRisk: RiskCategory | null = null;
    if (/\bhigh[\s-]?risk\b/.test(q) && !/\bmedium\b/.test(q) && !/\blow\b/.test(q)) {
      targetRisk = 'High';
    } else if (/\bmedium[\s-]?risk\b/.test(q) && !/\bhigh\b/.test(q)) {
      targetRisk = 'Medium';
    } else if (/\blow[\s-]?risk\b/.test(q) && !/\bhigh\b/.test(q)) {
      targetRisk = 'Low';
    }

    const filteredRisk = targetRisk
      ? scopedOpen.filter((i) => i.riskCategory === targetRisk)
      : scopedOpen;

    // Aggregate by customer + currency
    const custAgg = new Map<
      string,
      {
        customerId: string;
        customerName: string;
        currency: Currency;
        amount: number;
        count: number;
        riskSum: number;
        riskCategory: RiskCategory;
      }
    >();

    for (const inv of filteredRisk) {
      const k = `${inv.customerId}|${inv.currency}`;
      const existing = custAgg.get(k);
      if (existing) {
        existing.amount += inv.totalOpenAmount;
        existing.count += 1;
        existing.riskSum += inv.riskScore;
      } else {
        custAgg.set(k, {
          customerId: inv.customerId,
          customerName: inv.customerName,
          currency: inv.currency,
          amount: inv.totalOpenAmount,
          count: 1,
          riskSum: inv.riskScore,
          riskCategory: inv.riskCategory,
        });
      }
    }

    const ranked = Array.from(custAgg.values()).sort((a, b) => b.amount - a.amount);
    const label = targetRisk ? `${targetRisk}-Risk` : 'All Risk Tiers';

    table = {
      title: `Top ${label} Customers by Pending Exposure`,
      columns: ['Customer Name', 'Customer ID', 'Currency', 'Invoices', 'Pending Balance', 'Avg Risk Score'],
      rows: ranked.slice(0, 12).map((c) => [
        c.customerName,
        c.customerId,
        c.currency,
        c.count,
        fmtMoney(c.amount, c.currency),
        `${(c.riskSum / c.count).toFixed(1)}%`,
      ]),
    };

    const slices = currencyFilter === 'CAD' ? dashboard.riskSplitCAD : dashboard.riskSplitUSD;
    chart = {
      title: `${currencyFilter ?? 'USD'} Risk Exposure Breakdown`,
      type: 'pie',
      xKey: 'label',
      yKeys: [{ key: 'amount', label: 'Balance', color: '#0D9488' }],
      currency: currencyFilter ?? 'USD',
      data: slices.map((s) => ({
        label: s.riskCategory,
        amount: fmtCompact(s.amount),
      })),
    };

    verifiedFacts.riskBreakdown = {
      filterApplied: label,
      matchingInvoices: filteredRisk.length,
      matchingCustomers: ranked.length,
      usdSplit: dashboard.riskSplitUSD,
      cadSplit: dashboard.riskSplitCAD,
      topCustomers: ranked.slice(0, 5).map((c) => ({
        name: c.customerName,
        currency: c.currency,
        amount: fmtMoney(c.amount, c.currency),
        avgRisk: Number((c.riskSum / c.count).toFixed(1)),
      })),
    };
  } else {
    // General pending USD & CAD overview
    table = {
      title: 'Pending Receivables Summary (USD & CAD)',
      columns: ['Currency', 'Pending Invoices', 'Total Outstanding', 'Risk-Adjusted Expected', 'High-Risk Balance'],
      rows: [
        [
          'USD',
          dashboard.pendingUSDCount,
          fmtMoney(dashboard.outstandingUSD, 'USD'),
          fmtMoney(dashboard.expectedCollectionsUSD, 'USD'),
          fmtMoney(dashboard.riskSplitUSD.find((s) => s.riskCategory === 'High')?.amount ?? 0, 'USD'),
        ],
        [
          'CAD',
          dashboard.pendingCADCount,
          fmtMoney(dashboard.outstandingCAD, 'CAD'),
          fmtMoney(dashboard.expectedCollectionsCAD, 'CAD'),
          fmtMoney(dashboard.riskSplitCAD.find((s) => s.riskCategory === 'High')?.amount ?? 0, 'CAD'),
        ],
      ],
    };

    chart = {
      title: 'USD vs CAD Pending Risk Split (Invoice Count)',
      type: 'bar',
      xKey: 'risk',
      yKeys: [
        { key: 'USD', label: 'USD Invoices', color: '#0F172A' },
        { key: 'CAD', label: 'CAD Invoices', color: '#0D9488' },
      ],
      data: ['High', 'Medium', 'Low'].map((r) => ({
        risk: `${r} Risk`,
        USD: dashboard.riskSplitUSD.find((s) => s.riskCategory === r)?.count ?? 0,
        CAD: dashboard.riskSplitCAD.find((s) => s.riskCategory === r)?.count ?? 0,
      })),
    };

    verifiedFacts.usdRiskSplit = dashboard.riskSplitUSD;
    verifiedFacts.cadRiskSplit = dashboard.riskSplitCAD;
  }

  let answer = '';
  try {
    const ai = getGeminiClient();
    const response = await withGeminiTimeout(() =>
      ai.models.generateContent({
        model: GEMINI_MODEL,
        contents: `User question: "${question}"

Verified Database & ML Prediction Facts (JSON):
${JSON.stringify(verifiedFacts, null, 2)}

Write a clear, concise, CFO-grade response (3–5 sentences max) that directly answers the user's question using ONLY the exact numbers in the JSON above. Keep USD and CAD strictly separate (never combine them into a single currency total). If the question touches liquidity or cash flow, clearly note that this dataset covers receivables only (no expense or opening cash balance columns). Do not invent any figures or markdown tables since an interactive table and chart are rendered below your answer.`,
        config: {
          systemInstruction:
            'You are the SME Financial Copilot for LedgerPulse. You answer strictly from real database records and ML predictions provided in context. Never fabricate numbers, never merge USD and CAD sums, and always keep explanations crisp and executive-ready.',
        },
      })
    );
    answer = (response.text ?? '').trim();
  } catch (err) {
    console.warn('Gemini Copilot fallback activated:', err instanceof Error ? err.message : err);
  }

  if (!answer) {
    answer = buildDeterministicCopilotFallback(dashboard, meta.referenceDate);
  }

  return {
    answer,
    table,
    chart,
    dataScopeNote: `Grounded in ${meta.fileName} (${meta.bestModelName}, as of ${meta.referenceDate})`,
  };
}

function buildDeterministicCopilotFallback(
  dashboard: ReturnType<typeof computeDashboardSummary>,
  referenceDate: string
): string {
  return (
    `As of ${referenceDate}, total pending receivables stand at ${fmtMoney(dashboard.outstandingUSD, 'USD')} across ${dashboard.pendingUSDCount.toLocaleString('en-US')} USD invoices and ${fmtMoney(dashboard.outstandingCAD, 'CAD')} across ${dashboard.pendingCADCount.toLocaleString('en-US')} CAD invoices (kept strictly separate). ` +
    `Risk-adjusted expected collections are ${fmtMoney(dashboard.expectedCollectionsUSD, 'USD')} (USD) and ${fmtMoney(dashboard.expectedCollectionsCAD, 'CAD')} (CAD), with ${dashboard.highRiskInvoicesCount.toLocaleString('en-US')} high-risk invoices (≥70% delay risk). ` +
    `Note: This dataset covers accounts receivable only and does not include expense or opening cash balance columns. See the interactive table and chart below for the detailed breakdown.`
  );
}
