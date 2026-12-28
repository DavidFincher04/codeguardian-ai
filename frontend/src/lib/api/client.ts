/**
 * Typed HTTP client for the CodeGuardian AI API (owner W8).
 *
 * - Same-origin base URL `/api/v1` with cookie credentials on every request.
 * - JSON bodies get `Content-Type: application/json`; `FormData` bodies never
 *   get a manually-set `Content-Type` so the browser supplies the boundary.
 * - `204` and empty bodies resolve to `undefined`.
 * - Error envelopes are parsed into `ApiError`; transport failures become an
 *   `ApiError` with `status: 0` and `code: "NETWORK_ERROR"`.
 */

import type { ErrorDetail } from "./types";

export const API_BASE_PATH = "/api/v1";

export class ApiError extends Error implements ErrorDetail {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown> | null;

  constructor(status: number, detail: ErrorDetail) {
    super(detail.message);
    this.name = "ApiError";
    this.status = status;
    this.code = detail.code;
    this.details = detail.details;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function resolveApiUrl(path: string): string {
  if (path.startsWith("/api/")) {
    return path;
  }
  return `${API_BASE_PATH}${path.startsWith("/") ? path : `/${path}`}`;
}

function parseErrorDetail(payload: unknown): ErrorDetail | null {
  if (!isRecord(payload)) {
    return null;
  }
  const envelope = payload.error;
  if (!isRecord(envelope)) {
    return null;
  }
  const { code, message, details } = envelope;
  if (typeof code !== "string" || typeof message !== "string") {
    return null;
  }
  return {
    code,
    message,
    details: isRecord(details) ? details : null,
  };
}

function fallbackErrorDetail(status: number): ErrorDetail {
  let code = "HTTP_ERROR";
  if (status === 401) code = "UNAUTHENTICATED";
  else if (status === 403) code = "FORBIDDEN";
  else if (status === 404) code = "NOT_FOUND";
  else if (status === 409) code = "CONFLICT";
  else if (status === 429) code = "RATE_LIMITED";
  else if (status >= 500) code = "INTERNAL_ERROR";

  return {
    code,
    message: `Request failed with status ${status}.`,
    details: null,
  };
}

function networkError(): ApiError {
  return new ApiError(0, {
    code: "NETWORK_ERROR",
    message: "Unable to reach the server. Check your connection and try again.",
    details: null,
  });
}

function parseJson(raw: string): { ok: true; value: unknown } | { ok: false } {
  try {
    return { ok: true, value: JSON.parse(raw) as unknown };
  } catch {
    return { ok: false };
  }
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }
  if (typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const url = resolveApiUrl(path);

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers,
      credentials: "include",
    });
  } catch (error) {
    if (error instanceof ApiError) {
      throw error;
    }
    throw networkError();
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let raw: string;
  try {
    raw = await response.text();
  } catch {
    throw networkError();
  }

  const trimmed = raw.trim();
  const parsed = trimmed === "" ? null : parseJson(trimmed);

  if (!response.ok) {
    const detail = parsed && parsed.ok ? parseErrorDetail(parsed.value) : null;
    throw new ApiError(response.status, detail ?? fallbackErrorDetail(response.status));
  }

  if (trimmed === "") {
    return undefined as T;
  }

  if (parsed && parsed.ok) {
    return parsed.value as T;
  }

  // A successful non-JSON response is returned as raw text only when the
  // server did not claim to send JSON.
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.toLowerCase().includes("json")) {
    throw new ApiError(response.status, {
      code: "INVALID_RESPONSE",
      message: "The server returned an unreadable response.",
      details: null,
    });
  }
  return raw as T;
}
