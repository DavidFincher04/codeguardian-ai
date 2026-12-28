/**
 * Grouped typed API client and TanStack Query keys (owner W8).
 *
 * W9–W11 must call the API through this module rather than creating a second
 * HTTP layer. All functions delegate to `apiRequest` so cookie credentials,
 * error-envelope parsing and network-error normalization stay consistent.
 */

import { apiRequest } from "./client";
import type {
  AnalyticsSummary,
  Finding,
  FindingSource,
  FunctionGraph,
  FunctionList,
  HealthResponse,
  Language,
  LoginRequest,
  ModelCardResponse,
  Page,
  RegisterRequest,
  ScanAccepted,
  ScanDetail,
  ScanFileList,
  ScanListItem,
  ScanReport,
  ScanStatus,
  Severity,
  User,
} from "./types";

export { ApiError, API_BASE_PATH, apiRequest } from "./client";
export * from "./types";

export interface ScanListParams {
  status?: ScanStatus;
  language?: Language;
  limit?: number;
  offset?: number;
}

export interface FindingListParams {
  severity?: Severity;
  source?: FindingSource;
  language?: Language;
  cwe?: string;
  file_id?: string;
  limit?: number;
  offset?: number;
}

type QueryValue = string | number | boolean | null | undefined;

function buildQuery(params?: Record<string, QueryValue>): string {
  if (!params) {
    return "";
  }
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

function jsonBody(method: string, body: unknown): RequestInit {
  return {
    method,
    body: JSON.stringify(body),
  };
}

export const api = {
  auth: {
    register: (body: RegisterRequest): Promise<User> =>
      apiRequest<User>("/auth/register", jsonBody("POST", body)),
    login: (body: LoginRequest): Promise<User> =>
      apiRequest<User>("/auth/login", jsonBody("POST", body)),
    logout: (): Promise<void> =>
      apiRequest<void>("/auth/logout", { method: "POST" }),
    me: (): Promise<User> => apiRequest<User>("/auth/me"),
  },

  scans: {
    /** `POST /scans` (multipart/form-data only). Do not set Content-Type. */
    create: (formData: FormData): Promise<ScanAccepted> =>
      apiRequest<ScanAccepted>("/scans", {
        method: "POST",
        body: formData,
      }),
    list: (params?: ScanListParams): Promise<Page<ScanListItem>> =>
      apiRequest<Page<ScanListItem>>(
        `/scans${buildQuery(params as Record<string, QueryValue> | undefined)}`,
      ),
    get: (scanId: string): Promise<ScanDetail> =>
      apiRequest<ScanDetail>(`/scans/${encodeURIComponent(scanId)}`),
    delete: (scanId: string): Promise<void> =>
      apiRequest<void>(`/scans/${encodeURIComponent(scanId)}`, {
        method: "DELETE",
      }),
    files: (scanId: string): Promise<ScanFileList> =>
      apiRequest<ScanFileList>(
        `/scans/${encodeURIComponent(scanId)}/files`,
      ),
  },

  results: {
    findings: (
      scanId: string,
      params?: FindingListParams,
    ): Promise<Page<Finding>> =>
      apiRequest<Page<Finding>>(
        `/scans/${encodeURIComponent(scanId)}/findings${buildQuery(
          params as Record<string, QueryValue> | undefined,
        )}`,
      ),
    functions: (scanId: string): Promise<FunctionList> =>
      apiRequest<FunctionList>(
        `/scans/${encodeURIComponent(scanId)}/functions`,
      ),
    graph: (scanId: string, functionId: string): Promise<FunctionGraph> =>
      apiRequest<FunctionGraph>(
        `/scans/${encodeURIComponent(scanId)}/functions/${encodeURIComponent(
          functionId,
        )}/graph`,
      ),
  },

  reports: {
    reportJson: (scanId: string): Promise<ScanReport> =>
      apiRequest<ScanReport>(
        `/scans/${encodeURIComponent(scanId)}/report?format=json`,
      ),
    /** Same-origin URL for opening/printing the HTML report (cookies apply). */
    reportHtmlUrl: (scanId: string): string =>
      `/api/v1/scans/${encodeURIComponent(scanId)}/report?format=html`,
  },

  analytics: {
    summary: (): Promise<AnalyticsSummary> =>
      apiRequest<AnalyticsSummary>("/analytics/summary"),
  },

  meta: {
    modelCard: (): Promise<ModelCardResponse> =>
      apiRequest<ModelCardResponse>("/meta/model-card"),
  },

  health: {
    get: (): Promise<HealthResponse> => apiRequest<HealthResponse>("/health"),
    health: (): Promise<HealthResponse> =>
      apiRequest<HealthResponse>("/health"),
  },
} as const;

/**
 * Query-key factories for TanStack Query. Prefix keys (`scans.all()`,
 * `findings.all(scanId)`) invalidate every cached variant below them.
 */
export const queryKeys = {
  auth: {
    me: () => ["auth", "me"] as const,
  },
  scans: {
    all: () => ["scans"] as const,
    list: (params?: ScanListParams) =>
      ["scans", "list", params ?? {}] as const,
  },
  scan: {
    detail: (scanId: string) => ["scans", scanId] as const,
  },
  files: {
    list: (scanId: string) => ["scans", scanId, "files"] as const,
  },
  findings: {
    all: (scanId: string) => ["scans", scanId, "findings"] as const,
    list: (scanId: string, params?: FindingListParams) =>
      ["scans", scanId, "findings", params ?? {}] as const,
  },
  functions: {
    list: (scanId: string) => ["scans", scanId, "functions"] as const,
  },
  graph: {
    detail: (scanId: string, functionId: string) =>
      ["scans", scanId, "functions", functionId, "graph"] as const,
  },
  report: {
    json: (scanId: string) => ["scans", scanId, "report"] as const,
  },
  analytics: {
    summary: () => ["analytics", "summary"] as const,
  },
  meta: {
    modelCard: () => ["meta", "model-card"] as const,
  },
} as const;
