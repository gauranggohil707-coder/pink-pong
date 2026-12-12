export interface ForecastPoint {
  date: string;
  predicted_balance: number;
  lower: number;
  upper: number;
}

export interface Alert {
  type: "shortfall" | "critical";
  date: string;
  message: string;
}

export interface ForecastResponse {
  horizon_days: number;
  forecast: ForecastPoint[];
  alerts: Alert[];
}

export interface InvoiceRisk {
  invoice_id: string;
  customer: string;
  amount: number;
  currency?: string;
  late_probability: number;
  expected_pay_date: string;
  suggestion: string;
}

export interface UploadResponse {
  status: "ok";
  invoices_count: number;
  transactions_days: number;
}

export interface ApiErrorBody {
  detail: string;
  errors?: string[];
}

export type UserRole = "owner" | "viewer";

export interface User {
  id: number;
  email: string;
  full_name: string;
  business_name: string;
  role: UserRole;
}

export interface AuthResponse {
  user: User;
}

export type ChatBlockType =
  | "kpi_cards"
  | "line_chart"
  | "bar_chart"
  | "pie_chart"
  | "comparison_chart"
  | "table"
  | "warning"
  | "reminder_drafts";

export interface UIBlock {
  type: ChatBlockType;
  data: Record<string, unknown>;
}

export interface ChatAction {
  id: string;
  label: string;
}

export interface ChatResponse {
  session_id: string;
  answer: string;
  blocks: UIBlock[];
  actions: ChatAction[];
  data_sources: string[];
  as_of_date?: string | null;
  status: "ok" | "partial" | "error";
}

export interface ChatHistoryItem {
  id: number;
  role: "user" | "assistant";
  content: string;
  blocks: UIBlock[];
  actions: ChatAction[];
  data_sources: string[];
  as_of_date?: string | null;
  status: "ok" | "partial" | "error";
  created_at: string;
}

export interface ChatHistoryResponse {
  session_id: string;
  messages: ChatHistoryItem[];
}

export interface RiskyCustomerSummary {
  customer: string;
  open_invoices: number;
  open_amount: number;
  at_risk_amount: number;
  max_late_probability: number;
  avg_expected_days_late: number;
  suggestion: string;
}

export interface AgeingBucket {
  bucket: string;
  amount: number;
  count: number;
}

export interface DashboardSummary {
  as_of_date: string;
  current_cash: number;
  last_30d_net: number | null;
  prior_30d_net: number | null;
  cash_change_pct: number | null;
  expected_collections_30d: number;
  expected_collections_count: number;
  overdue_amount: number;
  overdue_count: number;
  day_zero: {
    runs_out_in_window: boolean;
    day_zero_date: string | null;
    min_balance: number;
    min_balance_date: string | null;
  };
  top_risky_customers: RiskyCustomerSummary[];
  invoice_ageing: AgeingBucket[];
  total_open_receivables: number;
}

export interface SettingsStatus {
  gemini_configured: boolean;
  claude_configured: boolean;
  llm_configured: boolean;
  provider: string;
  model: string;
}
