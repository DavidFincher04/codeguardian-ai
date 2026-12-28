import { API_BASE_PATH, ApiError } from "@/lib/api";
import type {
  DiagnosticSeverity,
  FindingSource,
  GraphMode,
  Language,
  RiskBand,
  ScanStatus,
  Severity,
  SourceKind,
} from "@/lib/api/types";

/** Polling cadence for non-terminal scans (W11 contract: every 2 seconds). */
export const REPORT_POLL_INTERVAL_MS = 2000;

export const SEVERITIES: readonly Severity[] = [
  "critical",
  "high",
  "medium",
  "low",
  "info",
];

export const RISK_BANDS: readonly RiskBand[] = ["low", "medium", "high"];

export const FINDING_SOURCES: readonly FindingSource[] = ["bandit", "semgrep"];

export const LANGUAGE_ORDER: readonly Language[] = [
  "python",
  "javascript",
  "typescript",
  "c",
  "cpp",
];

export const SEVERITY_HEADINGS: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export function isTerminalStatus(status: ScanStatus): boolean {
  return status === "completed" || status === "partial" || status === "failed";
}

export function isScanNotReadyError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    error.status === 409 &&
    error.code === "SCAN_NOT_READY"
  );
}

export function reportJsonUrl(scanId: string): string {
  return `${API_BASE_PATH}/scans/${encodeURIComponent(scanId)}/report?format=json`;
}

export type StatusTone = "neutral" | "info" | "success" | "warning" | "danger";

export function statusTone(status: ScanStatus): StatusTone {
  switch (status) {
    case "queued":
      return "neutral";
    case "running":
      return "info";
    case "completed":
      return "success";
    case "partial":
      return "warning";
    case "failed":
      return "danger";
  }
}

export function diagnosticTone(
  severity: DiagnosticSeverity,
): "info" | "warning" | "danger" {
  if (severity === "error") return "danger";
  if (severity === "warning") return "warning";
  return "info";
}

export function sourceKindLabel(kind: SourceKind): string {
  switch (kind) {
    case "paste":
      return "Pasted code";
    case "files":
      return "Uploaded files";
    case "zip":
      return "ZIP archive";
  }
}

export function scanStatusLabel(status: ScanStatus): string {
  switch (status) {
    case "queued":
      return "Queued";
    case "running":
      return "Running";
    case "completed":
      return "Completed";
    case "partial":
      return "Partial";
    case "failed":
      return "Failed";
  }
}

export function findingSourceLabel(source: FindingSource): string {
  return source === "bandit" ? "Bandit" : "Semgrep";
}

export function languageLabel(language: Language | string): string {
  switch (language) {
    case "python":
      return "Python";
    case "javascript":
      return "JavaScript";
    case "typescript":
      return "TypeScript";
    case "c":
      return "C";
    case "cpp":
      return "C++";
    default:
      return language;
  }
}

export function graphModeLabel(mode: GraphMode): string {
  return mode === "full" ? "Full graph" : "Lite graph";
}

/** Deterministic UTC text so timestamps render the same in every timezone. */
export function formatUtc(value: string | null | undefined): string {
  if (!value) return "\u2014";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${date.toISOString().slice(0, 19).replace("T", " ")} UTC`;
}

export function languageFindingEntries(
  byLanguage: Partial<Record<Language, number>>,
): Array<[string, number]> {
  const entries: Array<[string, number]> = [];
  const seen = new Set<string>();
  for (const language of LANGUAGE_ORDER) {
    const count = byLanguage[language];
    if (typeof count === "number" && count > 0) {
      entries.push([language, count]);
      seen.add(language);
    }
  }
  for (const [language, count] of Object.entries(byLanguage)) {
    if (!seen.has(language) && typeof count === "number" && count > 0) {
      entries.push([language, count]);
    }
  }
  return entries;
}

export function parseDispositionFilename(header: string | null): string | null {
  if (!header) return null;
  const utf8Match = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(header);
  if (utf8Match?.[1]) {
    const raw = utf8Match[1].trim().replace(/^"|"$/g, "");
    try {
      return decodeURIComponent(raw);
    } catch {
      return raw;
    }
  }
  const match = /filename\s*=\s*"?([^";]+)"?/i.exec(header);
  if (match?.[1]) return match[1].trim();
  return null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function fallbackDownloadError(status: number): ApiError {
  let code = "HTTP_ERROR";
  if (status === 401) code = "UNAUTHENTICATED";
  else if (status === 403) code = "FORBIDDEN";
  else if (status === 404) code = "NOT_FOUND";
  else if (status === 409) code = "CONFLICT";
  else if (status >= 500) code = "INTERNAL_ERROR";
  return new ApiError(status, {
    code,
    message: `Request failed with status ${status}.`,
    details: null,
  });
}

/** Convert a non-2xx fetch response into an `ApiError` without navigating. */
export async function apiErrorFromResponse(
  response: Response,
): Promise<ApiError> {
  let detail: {
    code: string;
    message: string;
    details: Record<string, unknown> | null;
  } | null = null;

  try {
    const raw = await response.text();
    if (raw.trim() !== "") {
      const payload = JSON.parse(raw) as unknown;
      if (isRecord(payload) && isRecord(payload.error)) {
        const { code, message, details } = payload.error;
        if (typeof code === "string" && typeof message === "string") {
          detail = {
            code,
            message,
            details: isRecord(details) ? details : null,
          };
        }
      }
    }
  } catch {
    // Non-JSON or unreadable error body; fall back to a status-only error.
  }

  if (detail) {
    return new ApiError(response.status, detail);
  }
  const fallback = fallbackDownloadError(response.status);
  return new ApiError(response.status, {
    code: fallback.code,
    message: fallback.message,
    details: fallback.details,
  });
}

export function describeDownloadError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return "Your session has expired or you are not signed in.";
    }
    if (error.status === 403) {
      return "You do not have permission to download this report.";
    }
    if (error.status === 404) {
      return "This scan could not be found. It may have been deleted.";
    }
    if (error.status === 409) {
      return "The report is not ready yet. Wait for the scan to finish and try again.";
    }
    if (error.status === 0 || error.code === "NETWORK_ERROR") {
      return (
        error.message ||
        "Unable to reach the server. Check your connection and try again."
      );
    }
    return error.message || "The report could not be downloaded. Please try again.";
  }
  return "Unable to reach the server. Check your connection and try again.";
}

/**
 * Save a Blob through a temporary same-origin anchor. Falls back to the
 * attachment URL when object URLs are unavailable (e.g. some test runtimes).
 */
export function triggerBrowserDownload(
  blob: Blob,
  filename: string,
  fallbackHref: string,
): void {
  const anchor = document.createElement("a");
  anchor.style.display = "none";
  anchor.rel = "noopener";
  anchor.download = filename;

  const canUseObjectUrl =
    typeof URL !== "undefined" && typeof URL.createObjectURL === "function";
  if (canUseObjectUrl) {
    const objectUrl = URL.createObjectURL(blob);
    anchor.href = objectUrl;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    if (typeof URL.revokeObjectURL === "function") {
      URL.revokeObjectURL(objectUrl);
    }
    return;
  }

  anchor.href = fallbackHref;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
}
