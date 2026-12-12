import type { ApiErrorBody } from "../types";

export class ApiError extends Error {
  status: number;
  body?: ApiErrorBody;
  isNetworkError: boolean;

  constructor(
    message: string,
    status: number,
    body?: ApiErrorBody,
    isNetworkError = false
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
    this.isNetworkError = isNetworkError;
  }
}

export function getValidationErrors(error: unknown): string[] {
  if (error instanceof ApiError && error.status === 422 && error.body?.errors?.length) {
    return error.body.errors;
  }
  return [];
}

export function getFriendlyErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.isNetworkError || error.status === 0) {
      return "Can't reach the server. Check that the backend is running.";
    }
    if (error.status === 404) {
      return "No data yet. Upload your files to get started.";
    }
    if (error.status === 422) {
      if (error.body?.errors && error.body.errors.length > 0) {
        return error.body.errors[0];
      }
      if (error.body?.detail) {
        return error.body.detail;
      }
      return "Please check your files and try again.";
    }
    if (error.status >= 500) {
      return "Something went wrong. Please try again.";
    }
  }

  if (error instanceof TypeError) {
    return "Can't reach the server. Check that the backend is running.";
  }

  return "Something went wrong. Please try again.";
}
