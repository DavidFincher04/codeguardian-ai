import { useEffect, useId, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams, useSearchParams } from "react-router-dom";

import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  PageHeader,
  Spinner,
  Tabs,
} from "@/components/ui";
import { ReportTab } from "@/features/report/ReportTab";
import { FindingsTab } from "@/features/findings/FindingsTab";
import { FunctionsTab } from "@/features/functions/FunctionsTab";
import { ApiError, api, queryKeys } from "@/lib/api";
import type { ScanDetail, ScanStatus } from "@/lib/api/types";
import { scanStatusColor } from "@/lib/colors";

import { DeleteScanDialog } from "./DeleteScanDialog";
import {
  formatStage,
  formatTimestampPair,
  getPipelineStepState,
  isActiveScanStatus,
  isTerminalScanStatus,
  PIPELINE_STEPS,
  SCAN_POLL_INTERVAL_MS,
  SCAN_STATUS_LABELS,
  SOURCE_KIND_LABELS,
} from "./format";
import { OverviewTab } from "./OverviewTab";
import styles from "./ScanWorkspacePage.module.css";

type WorkspaceTab = "overview" | "findings" | "functions" | "report";

const WORKSPACE_TABS: readonly WorkspaceTab[] = [
  "overview",
  "findings",
  "functions",
  "report",
];

function isWorkspaceTab(value: string | null): value is WorkspaceTab {
  return (
    value !== null && (WORKSPACE_TABS as readonly string[]).includes(value)
  );
}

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

function ScanProgressPanel({ scan }: { scan: ScanDetail }) {
  const progress = Math.max(0, Math.min(100, scan.progress));
  return (
    <Card padding="lg" className={styles.progressPanel}>
      <div className={styles.progressHeader}>
        <div>
          <h2 className={styles.progressTitle}>Scan in progress</h2>
          <p className={styles.progressSubtitle}>
            This page refreshes every 2 seconds while the scan is queued or
            running.
          </p>
        </div>
        <div className={styles.progressMeta}>
          <ScanStatusBadge status={scan.status} />
          <span className={styles.stageLabel}>
            Stage: {formatStage(scan.stage)}
          </span>
        </div>
      </div>

      <div className={styles.progressBarRow}>
        <div
          className={styles.progressTrack}
          role="progressbar"
          aria-label="Scan progress"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={progress}
          aria-valuetext={`${progress}% - ${formatStage(scan.stage)}`}
        >
          <span
            className={styles.progressFill}
            style={{ width: `${progress}%` }}
          />
        </div>
        <span className={styles.progressValue}>{progress}%</span>
      </div>

      <ol className={styles.pipelineList} aria-label="Scan pipeline">
        {PIPELINE_STEPS.map((step, index) => {
          const state = getPipelineStepState(index, scan.stage, scan.status);
          const stateLabel =
            state === "complete"
              ? "Complete"
              : state === "active"
                ? "In progress"
                : "Pending";
          return (
            <li
              key={step.stage}
              className={styles.pipelineStep}
              data-state={state}
              aria-current={state === "active" ? "step" : undefined}
            >
              <span className={styles.pipelineIndex} aria-hidden="true">
                {state === "complete" ? "\u2713" : index + 1}
              </span>
              <div className={styles.pipelineBody}>
                <p className={styles.pipelineLabel}>{step.label}</p>
                <p className={styles.pipelineDescription}>
                  {step.description}
                </p>
              </div>
              <span className={styles.pipelineState}>{stateLabel}</span>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function DiagnosticsBanner({ scan }: { scan: ScanDetail }) {
  const diagnostics = scan.summary.diagnostics;
  const isPartial = scan.status === "partial";
  if (!isPartial && diagnostics.length === 0) {
    return null;
  }
  return (
    <Alert
      variant={isPartial ? "warning" : "info"}
      title={
        isPartial
          ? "Scan completed with limitations"
          : "Scan completed with diagnostics"
      }
      className={styles.diagnosticsBanner}
    >
      <p className={styles.bannerText}>
        {isPartial
          ? "Some files, functions or analysis layers did not complete. Review the diagnostics below and in the Overview tab before relying on these results."
          : "The scan completed, but it reported diagnostics that may affect how you interpret the results."}
      </p>
      {diagnostics.length > 0 && (
        <ul className={styles.bannerList}>
          {diagnostics.slice(0, 5).map((diagnostic, index) => (
            <li key={`${diagnostic.code}-${diagnostic.stage}-${index}`}>
              <code className={styles.bannerCode}>{diagnostic.code}</code>{" "}
              {diagnostic.message}
            </li>
          ))}
        </ul>
      )}
      {diagnostics.length > 5 && (
        <p className={styles.bannerText}>
          {diagnostics.length - 5} more diagnostics are listed in the Overview
          tab.
        </p>
      )}
    </Alert>
  );
}

function isNotFoundError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    (error.status === 404 || error.code === "NOT_FOUND")
  );
}

export function ScanWorkspacePage() {
  const { id: scanIdParam } = useParams<{ id: string }>();
  const scanId = scanIdParam ?? "";
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const tabPrefix = useId().replace(/:/g, "");
  const [showDeleteDialog, setShowDeleteDialog] = useState(false);
  const previousStatusRef = useRef<ScanStatus | undefined>(undefined);

  const scanQuery = useQuery({
    queryKey: queryKeys.scan.detail(scanId),
    queryFn: () => api.scans.get(scanId),
    enabled: scanId.length > 0,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && isActiveScanStatus(status)
        ? SCAN_POLL_INTERVAL_MS
        : false;
    },
  });

  const scanStatus = scanQuery.data?.status;

  useEffect(() => {
    if (!scanStatus) {
      return;
    }
    const previousStatus = previousStatusRef.current;
    previousStatusRef.current = scanStatus;
    if (
      previousStatus &&
      isActiveScanStatus(previousStatus) &&
      isTerminalScanStatus(scanStatus)
    ) {
      void queryClient.invalidateQueries({
        queryKey: queryKeys.findings.all(scanId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.functions.list(scanId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.report.json(scanId),
      });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.analytics.summary(),
      });
    }
  }, [scanId, scanStatus, queryClient]);

  const rawTab = searchParams.get("tab");
  const activeTab: WorkspaceTab = isWorkspaceTab(rawTab) ? rawTab : "overview";

  const handleTabChange = (value: string) => {
    const nextTab = isWorkspaceTab(value) ? value : "overview";
    const nextParams = new URLSearchParams(searchParams);
    nextParams.set("tab", nextTab);
    nextParams.delete("finding");
    setSearchParams(nextParams);
  };

  if (scanQuery.isPending) {
    return (
      <div className={styles.page}>
        <PageHeader
          eyebrow="Scan workspace"
          title="Scan workspace"
          description="Loading scan details..."
        />
        <Card padding="lg" className={styles.loadingPanel}>
          <Spinner label="Loading scan" />
          <p>Loading scan details...</p>
        </Card>
      </div>
    );
  }

  if (scanQuery.isError) {
    if (isNotFoundError(scanQuery.error)) {
      return (
        <div className={styles.page}>
          <PageHeader eyebrow="Scan workspace" title="Scan workspace" />
          <EmptyState
            icon="?"
            title="Scan not found"
            description="This scan does not exist or is not available to your account. It may have been deleted."
            action={
              <Link className="cg-btn cg-btn--primary cg-btn--md" to="/app">
                Back to dashboard
              </Link>
            }
          />
        </div>
      );
    }
    return (
      <div className={styles.page}>
        <PageHeader eyebrow="Scan workspace" title="Scan workspace" />
        <ErrorState
          title="Could not load scan"
          error={scanQuery.error}
          onRetry={() => {
            void scanQuery.refetch();
          }}
        />
      </div>
    );
  }

  const scan = scanQuery.data;
  const active = isActiveScanStatus(scan.status);
  const created = formatTimestampPair(scan.created_at);

  const tabs = [
    {
      id: "overview",
      label: "Overview",
      content: <OverviewTab scan={scan} />,
    },
    {
      id: "findings",
      label: "Findings",
      content: (
        <FindingsTab
          scanId={scan.id}
          scanStatus={scan.status}
          files={scan.files}
          topCwes={scan.summary.top_cwes.map((entry) => entry.cwe)}
        />
      ),
    },
    {
      id: "functions",
      label: "Functions",
      content: <FunctionsTab scanId={scan.id} scanStatus={scan.status} />,
    },
    {
      id: "report",
      label: "Report",
      content: <ReportTab scanId={scan.id} />,
    },
  ];

  return (
    <div className={styles.page}>
      <PageHeader
        eyebrow="Scan workspace"
        title="Scan workspace"
        description={
          <span className={styles.headerSummary}>
            <span>Scan ID </span>
            <code className={styles.scanId}>{scan.id}</code>
          </span>
        }
        meta={
          <dl className={styles.metaList}>
            <div className={styles.metaItem}>
              <dt>Status</dt>
              <dd>
                <ScanStatusBadge status={scan.status} />
              </dd>
            </div>
            <div className={styles.metaItem}>
              <dt>Source</dt>
              <dd>{SOURCE_KIND_LABELS[scan.source_kind] ?? scan.source_kind}</dd>
            </div>
            <div className={styles.metaItem}>
              <dt>Created</dt>
              <dd>
                <time dateTime={scan.created_at}>
                  {created.absolute}
                  {created.relative ? ` (${created.relative})` : ""}
                </time>
              </dd>
            </div>
            <div className={styles.metaItem}>
              <dt>Engine</dt>
              <dd>{scan.engine_version}</dd>
            </div>
            <div className={styles.metaItem}>
              <dt>Model</dt>
              <dd>{scan.model_version ?? "Not available"}</dd>
            </div>
          </dl>
        }
        actions={
          <>
            <Link
              className="cg-btn cg-btn--secondary cg-btn--md"
              to="/app/scan/new"
            >
              New scan
            </Link>
            <Button
              variant="danger"
              onClick={() => setShowDeleteDialog(true)}
            >
              Delete scan
            </Button>
          </>
        }
      />

      {active && <ScanProgressPanel scan={scan} />}

      {scan.status === "failed" && (
        <Alert
          variant="error"
          title="Scan failed"
          className={styles.failureBanner}
        >
          <p className={styles.bannerText}>
            {scan.error_message ??
              "The scan failed before producing usable results. Start a new scan or review the diagnostics in the Overview tab."}
          </p>
        </Alert>
      )}

      {!active && scan.status !== "failed" && <DiagnosticsBanner scan={scan} />}

      <Tabs
        ariaLabel="Scan workspace sections"
        idPrefix={`${tabPrefix}-workspace`}
        value={activeTab}
        onChange={handleTabChange}
        tabs={tabs}
        className={styles.tabs}
      />

      {showDeleteDialog && (
        <DeleteScanDialog
          scanId={scan.id}
          onClose={() => setShowDeleteDialog(false)}
        />
      )}
    </div>
  );
}
