import type {
  Alert,
  ApiErrorBody,
  AuthResponse,
  ChatHistoryResponse,
  ChatResponse,
  DashboardSummary,
  ForecastResponse,
  InvoiceRisk,
  SettingsStatus,
  UploadResponse,
  User,
  UserRole,
} from "../types";
import { ApiError } from "./errors";

const API_BASE_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

let onSessionExpiredHandler: (() => void) | null = null;
let refreshPromise: Promise<boolean> | null = null;

export function setOnSessionExpired(handler: (() => void) | null): void {
  onSessionExpiredHandler = handler;
}

export function getCsrfTokenFromCookie(): string {
  if (typeof document === "undefined") {
    return "";
  }
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("csrf_token="));
  return match ? decodeURIComponent(match.split("=", 2)[1] || "") : "";
}

async function parseErrorBody(response: Response): Promise<ApiErrorBody | undefined> {
  try {
    const data = await response.json();
    if (data && typeof data === "object") {
      return {
        detail: typeof data.detail === "string" ? data.detail : "",
        errors: Array.isArray(data.errors)
          ? data.errors.filter((item: unknown): item is string => typeof item === "string")
          : undefined,
      };
    }
  } catch {
    return undefined;
  }
  return undefined;
}

async function tryRefreshSession(): Promise<boolean> {
  if (refreshPromise) {
    return refreshPromise;
  }
  refreshPromise = (async () => {
    try {
      const csrf = getCsrfTokenFromCookie();
      const resp = await fetch(`${API_BASE_URL}/api/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: csrf ? { "X-CSRF-Token": csrf } : {},
      });
      return resp.ok;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

async function requestJson<T>(
  path: string,
  init: RequestInit = {},
  options: { retryOn401?: boolean } = {}
): Promise<T> {
  const { retryOn401 = true } = options;
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(init.headers);

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCsrfTokenFromCookie();
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiError(
      "Can't reach the server. Check that the backend is running.",
      0,
      undefined,
      true
    );
  }

  if (
    response.status === 401 &&
    retryOn401 &&
    !path.startsWith("/api/auth/")
  ) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return requestJson<T>(path, init, { retryOn401: false });
    }
    onSessionExpiredHandler?.();
  }

  if (!response.ok) {
    const parsedBody = await parseErrorBody(response);
    throw new ApiError(
      parsedBody?.detail || "Request failed",
      response.status,
      parsedBody,
      false
    );
  }

  return (await response.json()) as T;
}

// Auth API
export async function getMe(): Promise<User> {
  return requestJson<User>("/api/auth/me", { method: "GET" }, { retryOn401: false });
}

export async function registerUser(payload: {
  email: string;
  password: string;
  full_name: string;
  business_name: string;
  role?: UserRole;
}): Promise<AuthResponse> {
  return requestJson<AuthResponse>(
    "/api/auth/register",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    { retryOn401: false }
  );
}

export async function loginUser(payload: {
  email: string;
  password: string;
  remember_me?: boolean;
}): Promise<AuthResponse> {
  return requestJson<AuthResponse>(
    "/api/auth/login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    { retryOn401: false }
  );
}

export async function logoutUser(): Promise<{ message: string }> {
  return requestJson<{ message: string }>(
    "/api/auth/logout",
    { method: "POST" },
    { retryOn401: false }
  );
}

export async function refreshSession(): Promise<AuthResponse> {
  return requestJson<AuthResponse>(
    "/api/auth/refresh",
    { method: "POST" },
    { retryOn401: false }
  );
}

export async function forgotPassword(email: string): Promise<{ message: string }> {
  return requestJson<{ message: string }>(
    "/api/auth/forgot-password",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    },
    { retryOn401: false }
  );
}

export async function resetPassword(
  token: string,
  new_password: string
): Promise<{ message: string }> {
  return requestJson<{ message: string }>(
    "/api/auth/reset-password",
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, new_password }),
    },
    { retryOn401: false }
  );
}

// Financial data API
export async function uploadData(
  invoices: File,
  transactions: File
): Promise<UploadResponse> {
  const formData = new FormData();
  formData.append("invoices", invoices);
  formData.append("transactions", transactions);

  return requestJson<UploadResponse>("/upload", {
    method: "POST",
    body: formData,
  });
}

export async function loadSampleData(): Promise<UploadResponse> {
  return requestJson<UploadResponse>("/api/data/load-sample", {
    method: "POST",
  });
}

export async function getForecast(days: 30 | 60 | 90): Promise<ForecastResponse> {
  return requestJson<ForecastResponse>(`/forecast?days=${days}`);
}

export async function getInvoiceRisk(limit = 200): Promise<InvoiceRisk[]> {
  return requestJson<InvoiceRisk[]>(`/invoices/risk?limit=${limit}&sort=risk`);
}

export async function getAlerts(): Promise<{ alerts: Alert[] }> {
  return requestJson<{ alerts: Alert[] }>("/alerts");
}

// AI CFO Chatbot API
export async function sendChatMessage(
  sessionId: string,
  message: string,
  signal?: AbortSignal
): Promise<ChatResponse> {
  return requestJson<ChatResponse>("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ session_id: sessionId, message }),
    signal,
  });
}

export async function getChatSuggestions(): Promise<{ suggestions: string[] }> {
  return requestJson<{ suggestions: string[] }>("/api/chat/suggestions");
}

export async function getChatHistory(sessionId: string): Promise<ChatHistoryResponse> {
  return requestJson<ChatHistoryResponse>(
    `/api/chat/session/${encodeURIComponent(sessionId)}`
  );
}

export async function clearChatSession(sessionId: string): Promise<{ status: string }> {
  return requestJson<{ status: string }>(
    `/api/chat/session/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" }
  );
}

export async function getDashboardSummary(): Promise<DashboardSummary> {
  return requestJson<DashboardSummary>("/api/dashboard/summary");
}

export async function getSettingsStatus(): Promise<SettingsStatus> {
  return requestJson<SettingsStatus>("/api/settings/status");
}

export async function saveGeminiKey(apiKey: string): Promise<SettingsStatus> {
  return requestJson<SettingsStatus>("/api/settings/gemini-key", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
}

export async function saveClaudeKey(apiKey: string): Promise<SettingsStatus> {
  return requestJson<SettingsStatus>("/api/settings/claude-key", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
}
