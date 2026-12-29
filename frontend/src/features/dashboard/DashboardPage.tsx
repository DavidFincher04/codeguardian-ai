import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  PageHeader,
  SeverityBadge,
  Spinner,
} from "@/components/ui";
import { api, queryKeys } from "@/lib/api";
import type {
  AnalyticsSummary,
  Language,
  ScanListItem,
  ScanStatus,
  Severity,
} from "@/lib/api/types";
import { scanStatusColor, severityColors } from "@/lib/colors";

import styles from "./DashboardPage.module.css";
import {
  formatStage,
  formatTimestampPair,
  formatUtcTimestamp,
  hasActiveScan,
  isActiveScanStatus,
  SCAN_POLL_INTERVAL_MS,
  SCAN_STATUS_LABELS,
} from "./format";

const SCAN_LIST_PARAMS = { limit: 20 } as const;
const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];
const LANGUAGE_LABELS: Record<Language, string> = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  c: "C",
  cpp: "C++",
};

function statusTone(
  status: ScanStatus,
): "neutral" | "info" | "success" | "warning" | "danger" {
  switch (status) {
    case "running":
      return "info";
    case "completed":
      return "success";
    case "partial":
      return "warning";
    case "failed":
      return "danger";
    default:
      return "neutral";
  }
}

function ScanStatusBadge({ status }: { status: ScanStatus }) {
  return (
    <Badge
      tone={statusTone(status)}
      dot
      dotColor={scanStatusColor(status)}
      className={styles.statusBadge}
    >
      {SCAN_STATUS_LABELS[status]}
    </Badge>
  );
}

function StatCard({
  label,
  value,
  detail,
  accent,
}: {
  label: string;
  value: number | string;
  detail?: string;
  accent?: string;
}) {
  return (
    <Card className={styles.statCard} padding="md">
      <p className={styles.statLabel}>{label}</p>
      <p className={styles.statValue} style={accent ? { color: accent } : undefined}>
        {value}
      </p>
      {detail && <p className={styles.statDetail}>{detail}</p>}
    </Card>
  );
}

function severityCount(
  analytics: AnalyticsSummary,
  severity: Severity,
): number {
  return analytics.findings_by_severity[severity] ?? 0;
}

function DashboardAnalytics({ analytics }: { analytics: AnalyticsSummary }) {
  const languageEntries = Object.entries(analytics.findings_by_language).filter(
    (entry): entry is [Language, number] =>
      typeof entry[1] === "number" && entry[1] > 0,
  );

  return (
    <>
      <section aria-labelledby="dashboard-stats-heading">
        <div className={styles.sectionHeadingRow}>
          <h2 id="dashboard-stats-heading" className={styles.sectionTitle}>
            Summary
          </h2>
          <p className={styles.sectionHint}>
            Aggregated across your scans. Counts update automatically while scans
            are running.
          </p>
        </div>
        <div className={styles.statGrid}>
          <StatCard label="Total scans" value={analytics.scans_total} />
          <StatCard label="Completed" value={analytics.scans_completed} />
          <StatCard label="Partial" value={analytics.scans_partial} />
          <StatCard label="Failed" value={analytics.scans_failed} />
          <StatCard label="In progress" value={analytics.scans_in_progress} />
          <StatCard
            label="Findings"
            value={analytics.findings_total}
            detail="Across all scans"
          />
          <StatCard
            label="High-risk functions"
            value={analytics.functions_high_risk}
            detail={`${analytics.functions_scored} ${
              analytics.functions_scored === 1 ? "function" : "functions"
            } scored`}
            accent={severityColors.high}
          />
        </div>
      </section>

      <div className={styles.twoColumn}>
        <Card className={styles.panel} padding="lg">
          <h2 className={styles.panelTitle}>Findings by severity</h2>
          <ul className={styles.severityList}>
            {SEVERITY_ORDER.map((severity) => (
              <li key={severity} className={styles.severityRow}>
                <SeverityBadge severity={severity} size="sm" />
                <span className={styles.severityCount}>
                  {severityCount(analytics, severity)}
                </span>
              </li>
            ))}
          </ul>
          <div className={styles.subtleDivider} />
          <h3 className={styles.subheading}>Findings by language</h3>
          {languageEntries.length > 0 ? (
            <ul className={styles.inlineList}>
              {languageEntries.map(([language, count]) => (
                <li key={language} className={styles.inlineListItem}>
                  <span>{LANGUAGE_LABELS[language] ?? language}</span>
                  <strong>{count}</strong>
                </li>
              ))}
            </ul>
          ) : (
            <p className={styles.mutedText}>No findings by language yet.</p>
          )}
        </Card>

        <Card className={styles.panel} padding="lg">
          <h2 className={styles.panelTitle}>Top CWEs</h2>
          {analytics.top_cwes.length > 0 ? (
            <ol className={styles.cweList}>
              {analytics.top_cwes.map((entry) => (
                <li key={entry.cwe} className={styles.cweRow}>
                  <code className={styles.codeTag}>{entry.cwe}</code>
                  <span className={styles.cweCount}>
                    {entry.count}{" "}
                    <span className={styles.cweCountLabel}>
                      {entry.count === 1 ? "finding" : "findings"}
                    </span>
                  </span>
                </li>
              ))}
            </ol>
          ) : (
            <p className={styles.mutedText}>
              No CWE categories have been reported yet.
            </p>
          )}
        </Card>
      </div>
    </>
  );
}

function RecentScansTable({ scans }: { scans: ScanListItem[] }) {
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <caption className="cg-visually-hidden">
          Recent scans, newest first
        </caption>
        <thead>
          <tr>
            <th scope="col">Scan</th>
            <th scope="col">Status</th>
            <th scope="col">Stage / progress</th>
            <th scope="col">Files</th>
            <th scope="col">Findings</th>
            <th scope="col">Created</th>
            <th scope="col">
              <span className="cg-visually-hidden">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {scans.map((scan) => {
            const active = isActiveScanStatus(scan.status);
            const { absolute, relative } = formatTimestampPair(scan.created_at);
            const progress = Math.max(0, Math.min(100, scan.progress));
            return (
              <tr key={scan.id}>
                <td>
                  <code className={styles.scanId} title={scan.id}>
                    {scan.id.slice(0, 8)}…
                  </code>
                  <span className={styles.sourceKind}>{scan.source_kind}</span>
                </td>
                <td>
                  <ScanStatusBadge status={scan.status} />
                </td>
                <td>
                  {active ? (
                    <div className={styles.progressCell}>
                      <span className={styles.progressLabel}>
                        {formatStage(scan.stage)}
                      </span>
                      <div
                        className={styles.progressTrack}
                        role="progressbar"
                        aria-label={`Scan progress for ${scan.id}`}
                        aria-valuemin={0}
                        aria-valuemax={100}
                        aria-valuenow={progress}
                      >
                        <span
                          className={styles.progressFill}
                          style={{ width: `${progress}%` }}
                        />
                      </div>
                      <span className={styles.progressValue}>{progress}%</span>
                    </div>
                  ) : (
                    <span className={styles.stageText}>
                      {formatStage(scan.stage)}
                    </span>
                  )}
                </td>
                <td className={styles.numberCell}>
                  {scan.summary.files_scanned}
                  <span className={styles.numberMuted}>
                    {" "}
                    / {scan.summary.files_total}
                  </span>
                </td>
                <td className={styles.numberCell}>
                  {scan.summary.findings_total}
                </td>
                <td>
                  <time
                    className={styles.timestamp}
                    dateTime={scan.created_at}
                    title={formatUtcTimestamp(scan.created_at)}
                  >
                    <span>{absolute}</span>
                    {relative && (
                      <span className={styles.relativeTime}>({relative})</span>
                    )}
                  </time>
                </td>
                <td className={styles.actionCell}>
                  <Link
                    className="cg-btn cg-btn--secondary cg-btn--sm"
                    to={`/app/scans/${scan.id}`}
                    aria-label={`Open workspace for scan ${scan.id}`}
                  >
                    Open workspace
                  </Link>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function DashboardPage() {
  const scansQuery = useQuery({
    queryKey: queryKeys.scans.list(SCAN_LIST_PARAMS),
    queryFn: () => api.scans.list(SCAN_LIST_PARAMS),
    refetchInterval: (query) =>
      hasActiveScan(query.state.data?.items)
        ? SCAN_POLL_INTERVAL_MS
        : false,
  });

  const analyticsQuery = useQuery({
    queryKey: queryKeys.analytics.summary(),
    queryFn: () => api.analytics.summary(),
    refetchInterval: (query) =>
      hasActiveScan(query.state.data?.recent_scans)
        ? SCAN_POLL_INTERVAL_MS
        : false,
  });

  const scans = scansQuery.data?.items ?? [];

  return (
    <div className={styles.page}>
      <PageHeader
        eyebrow="Security workbench"
        title="Dashboard"
        description="Track scan activity, triage findings and review the functions that need attention."
      />

      {analyticsQuery.isPending ? (
        <Card className={styles.loadingPanel} padding="lg">
          <Spinner label="Loading dashboard summary" />
          <p>Loading dashboard summary…</p>
        </Card>
      ) : analyticsQuery.isError ? (
        <ErrorState
          title="Could not load dashboard summary"
          error={analyticsQuery.error}
          onRetry={() => {
            void analyticsQuery.refetch();
          }}
        />
      ) : (
        <DashboardAnalytics analytics={analyticsQuery.data} />
      )}

      <section
        className={styles.recentSection}
        aria-labelledby="recent-scans-heading"
      >
        <div className={styles.sectionHeadingRow}>
          <h2 id="recent-scans-heading" className={styles.sectionTitle}>
            Recent scans
          </h2>
          <p className={styles.sectionHint}>
            Select a scan to open its overview, findings, functions and report.
          </p>
        </div>

        {scansQuery.isPending ? (
          <Card className={styles.loadingPanel} padding="lg">
            <Spinner label="Loading recent scans" />
            <p>Loading recent scans…</p>
          </Card>
        ) : scansQuery.isError ? (
          <ErrorState
            title="Could not load recent scans"
            error={scansQuery.error}
            onRetry={() => {
              void scansQuery.refetch();
            }}
          />
        ) : scans.length === 0 ? (
          <EmptyState
            icon="+"
            title="No scans yet"
            description="Start your first scan by pasting code or uploading source files. Submitted code is analyzed as text only and is never executed or compiled."
            action={
              <Link
                className="cg-btn cg-btn--primary cg-btn--md"
                to="/app/scan/new"
              >
                New scan
              </Link>
            }
          />
        ) : (
          <Card padding="none" className={styles.tableCard}>
            <RecentScansTable scans={scans} />
          </Card>
        )}
      </section>
    </div>
  );
}
