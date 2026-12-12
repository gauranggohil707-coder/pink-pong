import type {
  Alert,
  ApiErrorBody,
  ForecastResponse,
  InvoiceRisk,
  UploadResponse,
} from "../types";
import { ApiError } from "./errors";

const API_BASE_URL = (
  import.meta.env.VITE_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiError(
      "Can't reach the server. Check that the backend is running.",
      0,
      undefined,
      true
    );
  }

  if (!response.ok) {
    let parsedBody: ApiErrorBody | undefined;
    try {
      const data = await response.json();
      if (data && typeof data === "object") {
        parsedBody = {
          detail: typeof data.detail === "string" ? data.detail : "",
          errors: Array.isArray(data.errors)
            ? data.errors.filter((item: unknown): item is string => typeof item === "string")
            : undefined,
        };
      }
    } catch {
      parsedBody = undefined;
    }

    throw new ApiError(
      parsedBody?.detail || "Request failed",
      response.status,
      parsedBody,
      false
    );
  }

  return (await response.json()) as T;
}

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

export async function getForecast(days: 30 | 60 | 90): Promise<ForecastResponse> {
  return requestJson<ForecastResponse>(`/forecast?days=${days}`);
}

export async function getInvoiceRisk(limit = 200): Promise<InvoiceRisk[]> {
  return requestJson<InvoiceRisk[]>(`/invoices/risk?limit=${limit}&sort=risk`);
}

export async function getAlerts(): Promise<{ alerts: Alert[] }> {
  return requestJson<{ alerts: Alert[] }>("/alerts");
}
