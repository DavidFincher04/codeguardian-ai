import type { ScanListItem, ScanStatus } from "@/lib/api/types";

export const SCAN_POLL_INTERVAL_MS = 2000;

export const SCAN_STATUS_LABELS: Readonly<Record<ScanStatus, string>> = {
  queued: "Queued",
  running: "Running",
  completed: "Completed",
  partial: "Partial",
  failed: "Failed",
};

export function isActiveScanStatus(status: ScanStatus): boolean {
  return status === "queued" || status === "running";
}

export function hasActiveScan(scans: ScanListItem[] | undefined): boolean {
  return Boolean(scans?.some((scan) => isActiveScanStatus(scan.status)));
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
