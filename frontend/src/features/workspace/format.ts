import type { ScanStage, ScanStatus, SourceKind } from "@/lib/api/types";

export const SCAN_POLL_INTERVAL_MS = 2000;

export const SCAN_STATUS_LABELS: Readonly<Record<ScanStatus, string>> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  partial: "Partial",
  failed: "Failed",
};

export const SOURCE_KIND_LABELS: Readonly<Record<SourceKind, string>> = {
  paste: "Pasted code",
  files: "Uploaded files",
  zip: "ZIP archive",
};

export function isActiveScanStatus(status: ScanStatus): boolean {
  return status === "queued" || status === "running";
}

export function isTerminalScanStatus(status: ScanStatus): boolean {
  return !isActiveScanStatus(status);
}

export interface PipelineStep {
  stage: Exclude<ScanStage, "queued" | "done" | "failed">;
  label: string;
  description: string;
}

export const PIPELINE_STEPS: readonly PipelineStep[] = [
  {
    stage: "detecting",
    label: "Detect",
    description: "Identify languages, files and functions.",
  },
  {
    stage: "sast",
    label: "Static analysis",
    description: "Run Bandit and Semgrep rules.",
  },
  {
    stage: "cag",
    label: "Build graphs",
    description: "Build CAG-style function graphs.",
  },
  {
    stage: "scoring",
    label: "Score functions",
    description: "Score function risk with the graph model.",
  },
  {
    stage: "summarizing",
    label: "Summarize",
    description: "Aggregate counts, diagnostics and the report.",
  },
];

export type PipelineStepState = "complete" | "active" | "pending";

/** Step state derived from the current stage reported by the backend. */
export function getPipelineStepState(
  stepIndex: number,
  scanStage: ScanStage,
  status: ScanStatus,
): PipelineStepState {
  if (status === "completed" || status === "partial" || scanStage === "done") {
    return "complete";
  }
  if (status === "failed" || scanStage === "failed" || scanStage === "queued") {
    return "pending";
  }
  const currentIndex = PIPELINE_STEPS.findIndex(
    (step) => step.stage === scanStage,
  );
  if (currentIndex < 0) {
    return "pending";
  }
  if (stepIndex < currentIndex) {
    return "complete";
  }
  if (stepIndex === currentIndex) {
    return "active";
  }
  return "pending";
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

/** Stable absolute timestamp, e.g. `2026-12-27 10:00 UTC`. */
export function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(
    date.getUTCDate(),
  )} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())} UTC`;
}

/** Short relative label such as "5 minutes ago" or "in 2 hours". */
export function formatRelativeTime(iso: string, now = Date.now()): string {
  const timestamp = Date.parse(iso);
  if (Number.isNaN(timestamp)) {
    return "";
  }
  const deltaSeconds = Math.round((timestamp - now) / 1000);
  const abs = Math.abs(deltaSeconds);
  if (abs < 45) {
    return "just now";
  }
  const units: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ["year", 365 * 24 * 60 * 60],
    ["month", 30 * 24 * 60 * 60],
    ["day", 24 * 60 * 60],
    ["hour", 60 * 60],
    ["minute", 60],
  ];
  let unit: Intl.RelativeTimeFormatUnit = "minute";
  let divisor = 60;
  for (const [candidate, seconds] of units) {
    if (abs >= seconds) {
      unit = candidate;
      divisor = seconds;
      break;
    }
  }
  const value = Math.round(deltaSeconds / divisor);
  const formatter = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  return formatter.format(value, unit);
}

export function formatTimestampPair(iso: string): {
  absolute: string;
  relative: string;
} {
  return {
    absolute: formatUtcTimestamp(iso),
    relative: formatRelativeTime(iso),
  };
}

export function formatStage(stage: string): string {
  return stage
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

/** Human-readable byte size, e.g. `1.2 KB`. */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    const kb = bytes / 1024;
    return `${kb >= 10 ? Math.round(kb) : kb.toFixed(1)} KB`;
  }
  const mb = bytes / (1024 * 1024);
  return `${mb.toFixed(2)} MB`;
}
