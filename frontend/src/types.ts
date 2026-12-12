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
