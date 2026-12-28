/**
 * API client placeholder (W0; owner W8 replaces it).
 *
 * W8 exports `apiRequest`, `ApiError` and the grouped `api` client from here
 * and `src/lib/api/index.ts`. W0 only provides a compiling stub.
 */

import type { ErrorDetail } from "./types";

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

export async function apiRequest<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  void path;
  void init;
  throw new Error("API client is not implemented in the W0 foundation");
}
