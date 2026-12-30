import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
} from "react";
import { Link } from "react-router-dom";

import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  RiskBandBadge,
  SeverityBadge,
  Spinner,
} from "@/components/ui";
import { api } from "@/lib/api";
import { ApiError } from "@/lib/api";
import type {
  Diagnostic,
  Finding,
  FunctionSummary,
  GraphMode,
  ScanDetail,
  ScanReport,
  Severity,
} from "@/lib/api/types";

import styles from "./ReportTab.module.css";
import {
  FINDING_SOURCES,
  REPORT_POLL_INTERVAL_MS,
  RISK_BANDS,
  SEVERITIES,
  SEVERITY_HEADINGS,
  apiErrorFromResponse,
  describeDownloadError,
  findingSourceLabel,
  formatUtc,
  graphModeLabel,
  isScanNotReadyError,
  isTerminalStatus,
  languageFindingEntries,
  languageLabel,
  parseDispositionFilename,
  reportJsonUrl,
  scanStatusLabel,
  sourceKindLabel,
  statusTone,
  triggerBrowserDownload,
} from "./reportUtils";

export interface ReportTabProps {
  scanId: string;
}

const HEADING_ID_PREFIX = "report-tab-heading";

function clampProgress(progress: number): number {
  if (!Number.isFinite(progress)) return 0;
  return Math.min(100, Math.max(0, Math.round(progress)));
}

function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}

function isNotFound(error: unknown): boolean {
  return error instanceof ApiError && error.status === 404;
}

function diagnosticContext(diagnostic: Diagnostic): string | null {
  const parts: string[] = [];
  if (diagnostic.filename) parts.push(diagnostic.filename);
  if (diagnostic.function_name) parts.push(`${diagnostic.function_name}()`);
  return parts.length > 0 ? parts.join(" · ") : null;
}

function findingLocation(finding: Finding): string {
  const start = finding.start_line;
  const end = finding.end_line;
  if (start === null && end === null) return finding.filename;
  if (end === null || end === start) return `${finding.filename}:${start}`;
  return `${finding.filename}:${start}-${end}`;
}

function functionLocation(fn: FunctionSummary): string {
  return `${fn.filename}:${fn.start_line}-${fn.end_line}`;
}

function probabilityText(probability: number | null): string {
  if (probability === null || probability === undefined) return "Not scored";
  if (!Number.isFinite(probability)) return String(probability);
  return probability.toFixed(3);
}

export function ReportTab({ scanId }: ReportTabProps) {
  const headingId = `${HEADING_ID_PREFIX}-${useId()}`;
  const reportHtmlUrl = api.reports.reportHtmlUrl(scanId);

  // Scan detail / polling state -------------------------------------------
  const [scan, setScan] = useState<ScanDetail | null>(null);
  const [scanError, setScanError] = useState<unknown>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [scanReloadKey, setScanReloadKey] = useState(0);
  const [notReady, setNotReady] = useState(false);

  // Report preview state --------------------------------------------------
  const [report, setReport] = useState<ScanReport | null>(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportError, setReportError] = useState<unknown>(null);
  const reportRequestId = useRef(0);

  // Download / print state ------------------------------------------------
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const [printFrameOpen, setPrintFrameOpen] = useState(false);
  const printFrameRef = useRef<HTMLIFrameElement | null>(null);
  const mountedRef = useRef(true);
  const scanStatusRef = useRef<ScanDetail["status"] | null>(null);

  scanStatusRef.current = scan?.status ?? null;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // Reset everything when the scan id changes and invalidate in-flight
  // report requests so a stale response cannot overwrite the new view.
  useEffect(() => {
    reportRequestId.current += 1;
    setScan(null);
    setScanError(null);
    setInitialLoading(true);
    setNotReady(false);
    setReport(null);
    setReportLoading(false);
    setReportError(null);
    setDownloading(false);
    setDownloadError(null);
    setPrintFrameOpen(false);
  }, [scanId]);

  // Initial scan fetch (and retry after an error).
  useEffect(() => {
    let cancelled = false;
    setInitialLoading(true);
    setScanError(null);

    api.scans.get(scanId).then(
      (detail) => {
        if (cancelled) return;
        setScan(detail);
        setInitialLoading(false);
      },
      (error: unknown) => {
        if (cancelled) return;
        setInitialLoading(false);
        if (isScanNotReadyError(error)) {
          // 409 SCAN_NOT_READY means "still working", not a fatal failure.
          setNotReady(true);
          return;
        }
        setScanError(error);
      },
    );

    return () => {
      cancelled = true;
    };
  }, [scanId, scanReloadKey]);

  const loadReport = useCallback(() => {
    const requestId = ++reportRequestId.current;
    setReportLoading(true);
    setReportError(null);

    api.reports.reportJson(scanId).then(
      (data) => {
        if (!mountedRef.current || requestId !== reportRequestId.current) return;
        setReport(data);
        setReportLoading(false);
        setNotReady(false);
      },
      (error: unknown) => {
        if (!mountedRef.current || requestId !== reportRequestId.current) return;
        setReportLoading(false);
        if (isScanNotReadyError(error)) {
          if (scanStatusRef.current === "failed") {
            // A failed scan's report will not become ready later; surface it.
            setReportError(error);
          } else {
            setNotReady(true);
          }
          return;
        }
        setReportError(error);
      },
    );
  }, [scanId]);

  // Fetch the report preview once the scan reaches a terminal state.
  useEffect(() => {
    if (!scan || !isTerminalStatus(scan.status)) return;
    if (report || reportLoading || reportError || notReady) return;
    loadReport();
  }, [scan, report, reportLoading, reportError, notReady, loadReport]);

  const scanIsTerminal = scan !== null && isTerminalStatus(scan.status);
  const shouldPoll =
    !initialLoading &&
    scanError === null &&
    (!scan || !scanIsTerminal || notReady);

  // Poll while non-terminal (or while a terminal scan still reports 409).
  useEffect(() => {
    if (!shouldPoll) return;
    let cancelled = false;

    const tick = async () => {
      if (cancelled) return;
      if (scanStatusRef.current !== null && isTerminalStatus(scanStatusRef.current)) {
        // The scan already reported terminal but the report returned
        // 409 SCAN_NOT_READY; retry the report endpoint.
        loadReport();
        return;
      }
      try {
        const detail = await api.scans.get(scanId);
        if (cancelled) return;
        setScan(detail);
        setScanError(null);
        if (isTerminalStatus(detail.status)) {
          setNotReady(false);
        }
      } catch (error: unknown) {
        if (cancelled) return;
        if (isScanNotReadyError(error)) {
          setNotReady(true);
          return;
        }
        // Keep polling with the last known scan state; only surface the error
        // when we still have nothing to display.
        if (scanStatusRef.current === null) {
          setScanError(error);
        }
      }
    };

    const timer = window.setInterval(() => {
      void tick();
    }, REPORT_POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [shouldPoll, scanId, loadReport]);

  // Clean up the hidden print iframe handler on unmount.
  useEffect(() => {
    return () => {
      const frame = printFrameRef.current;
      if (frame) {
        frame.onload = null;
      }
    };
  }, []);

  const retryScan = useCallback(() => {
    setScanError(null);
    setScanReloadKey((key) => key + 1);
  }, []);

  const retryReport = useCallback(() => {
    setReportError(null);
    loadReport();
  }, [loadReport]);

  const handleDownload = useCallback(async () => {
    setDownloading(true);
    setDownloadError(null);
    const url = reportJsonUrl(scanId);
    try {
      const response = await fetch(url, {
        method: "GET",
        credentials: "include",
        headers: { Accept: "application/json" },
      });
      if (!response.ok) {
        throw await apiErrorFromResponse(response);
      }
      const blob = await response.blob();
      const filename =
        parseDispositionFilename(response.headers.get("Content-Disposition")) ??
        `codeguardian-report-${scanId}.json`;
      triggerBrowserDownload(blob, filename, url);
    } catch (error: unknown) {
      if (mountedRef.current) {
        setDownloadError(describeDownloadError(error));
      }
    } finally {
      if (mountedRef.current) {
        setDownloading(false);
      }
    }
  }, [scanId]);

  const triggerFramePrint = useCallback(
    (frame: HTMLIFrameElement) => {
      try {
        const win = frame.contentWindow;
        if (!win || typeof win.print !== "function") {
          window.open(reportHtmlUrl, "_blank", "noopener,noreferrer");
          return;
        }
        win.focus();
        win.print();
      } catch {
        window.open(reportHtmlUrl, "_blank", "noopener,noreferrer");
      }
    },
    [reportHtmlUrl],
  );

  const handlePrintFrameLoad = useCallback(
    (event: ChangeEvent<HTMLIFrameElement>) => {
      triggerFramePrint(event.currentTarget);
    },
    [triggerFramePrint],
  );

  const handlePrintClick = useCallback(() => {
    if (printFrameOpen && printFrameRef.current) {
      triggerFramePrint(printFrameRef.current);
      return;
    }
    setPrintFrameOpen(true);
  }, [printFrameOpen, triggerFramePrint]);

  // ---------------------------------------------------------------------
  // Render: header
  // ---------------------------------------------------------------------
  const header = (
    <div className={styles.header}>
      <div>
        <h2 id={headingId} className={styles.title}>
          Scan report
        </h2>
        <p className={styles.subtitle}>
          Download, print or preview the report for scan{" "}
          <code className={styles.mono}>{scanId}</code>.
        </p>
      </div>
      {scan && (
        <Badge tone={statusTone(scan.status)} dot>
          {scanStatusLabel(scan.status)}
        </Badge>
      )}
    </div>
  );

  // ---------------------------------------------------------------------
  // Render: initial loading
  // ---------------------------------------------------------------------
  if (initialLoading) {
    return (
      <section className={styles.root} aria-labelledby={headingId}>
        {header}
        <Card padding="lg">
          <div className={styles.loadingRow} role="status">
            <Spinner size="md" label="Loading scan" />
            <span>Loading scan details…</span>
          </div>
        </Card>
      </section>
    );
  }

  // ---------------------------------------------------------------------
  // Render: scan fetch error
  // ---------------------------------------------------------------------
  if (scanError !== null) {
    const notFound = isNotFound(scanError);
    const unauthorized = isUnauthorized(scanError);
    const title = notFound
      ? "Scan not found"
      : unauthorized
        ? "Sign in required"
        : "Unable to load scan";
    const message = notFound
      ? "This scan could not be found. It may have been deleted, or the link is incorrect."
      : unauthorized
        ? "Your session has expired or you are not signed in. Sign in again to view this report."
        : scanError instanceof ApiError && scanError.status === 0
          ? scanError.message ||
            "Unable to reach the server. Check your connection and try again."
          : undefined;

    return (
      <section className={styles.root} aria-labelledby={headingId}>
        {header}
        <div className={styles.errorWrap}>
          <ErrorState
            title={title}
            message={message}
            error={notFound || unauthorized ? undefined : scanError}
            onRetry={retryScan}
            retryLabel="Try again"
          />
          <p className={styles.errorLinks}>
            {unauthorized ? (
              <Link to="/login">Sign in</Link>
            ) : (
              <Link to="/app">Back to dashboard</Link>
            )}
            {unauthorized && <Link to="/app">Back to dashboard</Link>}
          </p>
        </div>
      </section>
    );
  }

  // ---------------------------------------------------------------------
  // Render: in-progress (queued / running, or report 409 not ready yet)
  // ---------------------------------------------------------------------
  if (!scan || !isTerminalStatus(scan.status)) {
    const progress = scan ? clampProgress(scan.progress) : null;
    return (
      <section className={styles.root} aria-labelledby={headingId}>
        {header}
        <Card padding="lg" className={styles.progressCard}>
          <div className={styles.progressHeader}>
            <Spinner size="md" label="Scan in progress" />
            <div>
              <h3 className={styles.progressTitle}>
                Report is available when the scan finishes
              </h3>
              <p className={styles.progressMessage}>
                This scan is still being analysed. Report download, print and
                preview will appear here automatically once it reaches a
                terminal state.
              </p>
            </div>
          </div>
          <div className={styles.progressMeta}>
            {scan ? (
              <>
                <Badge tone={statusTone(scan.status)} dot>
                  {scanStatusLabel(scan.status)}
                </Badge>
                <span>Stage: {scan.stage}</span>
                {progress !== null && <span>{progress}% complete</span>}
              </>
            ) : (
              <Badge tone="info" dot>
                Waiting for scan
              </Badge>
            )}
          </div>
          {progress !== null && (
            <div
              className={styles.progressTrack}
              role="progressbar"
              aria-label="Scan progress"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={progress}
            >
              <div
                className={styles.progressFill}
                style={{ width: `${progress}%` }}
              />
            </div>
          )}
          <p className={styles.progressHint}>
            Checking again every {REPORT_POLL_INTERVAL_MS / 1000} seconds. The
            check stops automatically when the scan finishes.
          </p>
        </Card>
      </section>
    );
  }

  // ---------------------------------------------------------------------
  // Render: terminal scan (completed / partial / failed)
  // ---------------------------------------------------------------------
  const summary = scan.summary;
  const languageEntries = languageFindingEntries(summary.findings_by_language);
  const isFailed = scan.status === "failed";

  return (
    <section className={styles.root} aria-labelledby={headingId}>
      {header}

      {(isFailed || scan.error_message) && (
        <div className={styles.alertStack}>
          <Alert
            variant={isFailed ? "error" : "warning"}
            title={isFailed ? "This scan failed" : "Scan reported an error"}
          >
            <p style={{ margin: 0 }}>
              {scan.error_message ||
                "The scan did not finish successfully. Any stored findings and functions are shown below as recorded."}
            </p>
          </Alert>
        </div>
      )}

      {notReady && (
        <div className={styles.alertStack}>
          <Alert variant="info" title="Report is not ready yet">
            <p style={{ margin: 0 }}>
              The scan has finished, but the report endpoint still reports{" "}
              <code>SCAN_NOT_READY</code>. Checking again every{" "}
              {REPORT_POLL_INTERVAL_MS / 1000} seconds.
            </p>
          </Alert>
        </div>
      )}

      {/* Actions -------------------------------------------------------- */}
      <Card padding="lg" className={styles.actionsCard}>
        <div>
          <h3 className={styles.cardTitle}>Report actions</h3>
          <p className={styles.actionsLead}>
            The server renders the authoritative report. Preview it below or
            download the machine-readable JSON.
          </p>
        </div>
        <div className={styles.actions}>
          <Button
            variant="primary"
            size="md"
            onClick={() => void handleDownload()}
            isLoading={downloading}
            aria-label="Download JSON report"
          >
            Download JSON
          </Button>
          <a
            className="cg-btn cg-btn--secondary cg-btn--md"
            href={reportHtmlUrl}
            target="_blank"
            rel="noopener noreferrer"
          >
            <span className="cg-btn__label">Open printable HTML</span>
          </a>
          <Button
            variant="secondary"
            size="md"
            onClick={handlePrintClick}
            aria-label="Print or save as PDF"
          >
            Print / Save as PDF
          </Button>
        </div>
        <p className={styles.note}>
          Use your browser's Print → Save as PDF; no server-side PDF is
          generated.
        </p>
        {downloadError !== null && (
          <Alert variant="error" title="Download failed">
            <p style={{ margin: 0 }}>{downloadError}</p>
          </Alert>
        )}
        {printFrameOpen && (
          <iframe
            ref={printFrameRef}
            className={styles.printFrame}
            src={reportHtmlUrl}
            title="Printable report"
            tabIndex={-1}
            aria-hidden="true"
            onLoad={handlePrintFrameLoad}
          />
        )}
      </Card>

      <div className={styles.grid}>
        {/* Metadata ----------------------------------------------------- */}
        <div className={styles.cardColumn}>
          <Card padding="lg">
            <h3 className={styles.cardTitle}>Scan metadata</h3>
            <dl className={styles.metaList}>
              <div>
                <dt>Scan ID</dt>
                <dd className={styles.mono}>{scan.id}</dd>
              </div>
              <div>
                <dt>Status</dt>
                <dd>
                  <Badge tone={statusTone(scan.status)} dot>
                    {scanStatusLabel(scan.status)}
                  </Badge>
                </dd>
              </div>
              <div>
                <dt>Created</dt>
                <dd>{formatUtc(scan.created_at)}</dd>
              </div>
              <div>
                <dt>Started</dt>
                <dd>{formatUtc(scan.started_at)}</dd>
              </div>
              <div>
                <dt>Completed</dt>
                <dd>{formatUtc(scan.completed_at)}</dd>
              </div>
              <div>
                <dt>Engine version</dt>
                <dd className={styles.mono}>{scan.engine_version || "—"}</dd>
              </div>
              <div>
                <dt>Model version</dt>
                <dd className={styles.mono}>{scan.model_version ?? "Not scored"}</dd>
              </div>
              <div>
                <dt>Graph mode</dt>
                <dd>{graphModeLabel(summary.graph_mode)}</dd>
              </div>
              <div>
                <dt>Source kind</dt>
                <dd>{sourceKindLabel(scan.source_kind)}</dd>
              </div>
            </dl>
          </Card>
        </div>

        {/* Summary ------------------------------------------------------ */}
        <div className={styles.cardColumn}>
          <Card padding="lg">
            <h3 className={styles.cardTitle}>Summary</h3>

            <div className={styles.statGrid}>
              <div className={styles.stat}>
                <span className={styles.statValue}>{summary.files_total}</span>
                <span className={styles.statLabel}>Files total</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.files_scanned}
                </span>
                <span className={styles.statLabel}>Files scanned</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.files_skipped}
                </span>
                <span className={styles.statLabel}>Files skipped</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.findings_total}
                </span>
                <span className={styles.statLabel}>Findings</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.functions_total}
                </span>
                <span className={styles.statLabel}>Functions total</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.functions_scored}
                </span>
                <span className={styles.statLabel}>Functions scored</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.functions_skipped}
                </span>
                <span className={styles.statLabel}>Functions skipped</span>
              </div>
              <div className={styles.stat}>
                <span className={styles.statValue}>
                  {summary.functions_failed}
                </span>
                <span className={styles.statLabel}>Functions failed</span>
              </div>
            </div>

            {summary.findings_capped && (
              <div className={styles.summaryBlock}>
                <Alert variant="info" title="Findings capped">
                  <p style={{ margin: 0 }}>
                    The number of recorded findings reached the configured cap;
                    not every potential finding may be listed.
                  </p>
                </Alert>
              </div>
            )}

            <div className={styles.summaryBlock}>
              <h4 className={styles.subheading}>Findings by severity</h4>
              <ul className={styles.countList}>
                {SEVERITIES.map((severity: Severity) => (
                  <li key={severity} className={styles.countItem}>
                    <SeverityBadge severity={severity} size="sm" />
                    <span className={styles.countValue}>
                      {summary.findings_by_severity[severity] ?? 0}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className={styles.summaryBlock}>
              <h4 className={styles.subheading}>Findings by source</h4>
              <ul className={styles.countList}>
                {FINDING_SOURCES.map((source) => (
                  <li key={source} className={styles.countItem}>
                    <Badge tone="neutral" size="sm">
                      {findingSourceLabel(source)}
                    </Badge>
                    <span className={styles.countValue}>
                      {summary.findings_by_source[source] ?? 0}
                    </span>
                  </li>
                ))}
              </ul>
            </div>

            <div className={styles.summaryBlock}>
              <h4 className={styles.subheading}>Findings by language</h4>
              {languageEntries.length === 0 ? (
                <p className={styles.muted}>No findings recorded.</p>
              ) : (
                <ul className={styles.countList}>
                  {languageEntries.map(([language, count]) => (
                    <li key={language} className={styles.countItem}>
                      <span>{languageLabel(language)}</span>
                      <span className={styles.countValue}>{count}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className={styles.summaryBlock}>
              <h4 className={styles.subheading}>
                Functions by risk band
                <span className={styles.srOnly}>
                  {" "}
                  (security-defect risk, C/C++ only)
                </span>
              </h4>
              <ul className={styles.countList}>
                {RISK_BANDS.map((band) => (
                  <li key={band} className={styles.countItem}>
                    <RiskBandBadge band={band} size="sm" />
                    <span className={styles.countValue}>
                      {summary.functions_by_band[band] ?? 0}
                    </span>
                  </li>
                ))}
                <li className={styles.countItem}>
                  <RiskBandBadge band={null} size="sm" />
                  <span className={styles.countValue}>
                    {(summary.functions_skipped ?? 0) +
                      (summary.functions_failed ?? 0)}
                  </span>
                </li>
              </ul>
              <p className={styles.muted} style={{ marginTop: "var(--space-2)" }}>
                <strong>Demo signal:</strong> risk bands are security-defect
                risk signals, not CWE predictions or exploit proofs. On its
                held-out test split the bundled cag-gnn-v1 model performs near
                random (ROC-AUC 0.53, 95% CI 0.49&ndash;0.57; accuracy 0.51;
                F1 0.50) and scores below the majority-class baseline (accuracy
                0.56); treat bands as a demonstration signal, not a working
                detector. Skipped or failed functions are shown as insufficient
                evidence and not scored.
              </p>
            </div>

            <div className={styles.summaryBlock}>
              <h4 className={styles.subheading}>Diagnostics</h4>
              {summary.diagnostics.length === 0 ? (
                <p className={styles.muted}>No diagnostics recorded.</p>
              ) : (
                <ul className={styles.diagnosticList}>
                  {summary.diagnostics.map((diagnostic, index) => (
                    <li
                      key={`${diagnostic.code}-${diagnostic.stage}-${index}`}
                    >
                      <Alert
                        variant={
                          diagnostic.severity === "error"
                            ? "error"
                            : diagnostic.severity === "warning"
                              ? "warning"
                              : "info"
                        }
                        title={`${diagnostic.code} (${diagnostic.stage})`}
                      >
                        <p>{diagnostic.message}</p>
                        {diagnosticContext(diagnostic) && (
                          <p className={styles.diagnosticMeta}>
                            {diagnosticContext(diagnostic)}
                          </p>
                        )}
                      </Alert>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </Card>
        </div>
      </div>

      {/* Report preview ------------------------------------------------- */}
      <Card padding="lg" className={styles.previewCard}>
        <div>
          <h3 className={styles.cardTitle}>Report preview</h3>
          <p className={styles.actionsLead}>
            Compact preview of the server-generated JSON report. Open the
            printable HTML for the complete formatted document.
          </p>
        </div>

        {reportLoading && (
          <div className={styles.previewLoading} role="status">
            <Spinner size="sm" label="Loading report preview" />
            <span>Loading report preview…</span>
          </div>
        )}

        {!reportLoading && reportError !== null && (
          <div className={styles.errorWrap}>
            <ErrorState
              title={
                isNotFound(reportError)
                  ? "Report not found"
                  : isUnauthorized(reportError)
                    ? "Sign in required"
                    : "Could not load the report preview"
              }
              message={
                isNotFound(reportError)
                  ? "No report is available for this scan."
                  : isUnauthorized(reportError)
                    ? "Your session has expired or you are not signed in."
                    : describeDownloadError(reportError)
              }
              error={
                isNotFound(reportError) || isUnauthorized(reportError)
                  ? undefined
                  : reportError
              }
              onRetry={retryReport}
              retryLabel="Retry preview"
            />
            <p className={styles.errorLinks}>
              {isUnauthorized(reportError) && (
                <Link to="/login">Sign in</Link>
              )}
              <Link to="/app">Back to dashboard</Link>
            </p>
          </div>
        )}

        {!reportLoading && reportError === null && report && (
          <ReportPreview report={report} />
        )}

        {!reportLoading && reportError === null && !report && !notReady && (
          <p className={styles.muted}>Report preview has not loaded yet.</p>
        )}
      </Card>
    </section>
  );
}

// -------------------------------------------------------------------------
// Report preview (renders every value as React text; never raw HTML)
// -------------------------------------------------------------------------

interface ReportPreviewProps {
  report: ScanReport;
}

function ReportPreview({ report }: ReportPreviewProps) {
  const findingsBySeverity = new Map<Severity, Finding[]>();
  for (const severity of SEVERITIES) {
    findingsBySeverity.set(severity, []);
  }
  for (const finding of report.findings) {
    const bucket = findingsBySeverity.get(finding.severity);
    if (bucket) {
      bucket.push(finding);
    } else {
      findingsBySeverity.set(finding.severity, [finding]);
    }
  }

  return (
    <div className={styles.previewBody}>
      <p className={styles.muted}>
        Report version {report.report_version} · generated{" "}
        {formatUtc(report.generated_at)} · graph mode{" "}
        {graphModeLabel(report.methodology.graph_mode as GraphMode)} · builder{" "}
        {report.methodology.builder_version}
      </p>

      <div className={styles.previewSection}>
        <h4>Findings ({report.findings.length})</h4>
        {report.findings.length === 0 ? (
          <EmptyState
            title="No findings"
            description="No findings were recorded for this scan."
            headingLevel={4}
          />
        ) : (
          SEVERITIES.map((severity) => {
            const bucket = findingsBySeverity.get(severity) ?? [];
            if (bucket.length === 0) return null;
            return (
              <div key={severity} className={styles.findingGroup}>
                <h5 className={styles.findingGroupTitle}>
                  <SeverityBadge severity={severity} size="sm" />
                  <span>
                    {SEVERITY_HEADINGS[severity]} ({bucket.length})
                  </span>
                </h5>
                <ul className={styles.findingList}>
                  {bucket.map((finding) => (
                    <li key={finding.id} className={styles.findingItem}>
                      <h6 className={styles.findingTitle}>{finding.title}</h6>
                      <p className={styles.findingMeta}>
                        <Badge tone="neutral" size="sm">
                          {findingSourceLabel(finding.source)}
                        </Badge>
                        <span>{languageLabel(finding.language)}</span>
                        <span className={styles.mono}>
                          {findingLocation(finding)}
                        </span>
                        <span className={styles.mono}>{finding.rule_id}</span>
                        {finding.cwe && (
                          <span className={styles.mono}>{finding.cwe}</span>
                        )}
                      </p>
                      <p className={styles.findingText}>{finding.message}</p>
                      {finding.explanation && (
                        <p className={styles.findingText}>
                          {finding.explanation}
                        </p>
                      )}
                      {finding.remediation && (
                        <p className={styles.findingText}>
                          <strong>Remediation:</strong> {finding.remediation}
                        </p>
                      )}
                      {finding.evidence && (
                        <pre className={styles.evidence}>
                          <code>{finding.evidence}</code>
                        </pre>
                      )}
                    </li>
                  ))}
                </ul>
              </div>
            );
          })
        )}
      </div>

      <div className={styles.previewSection}>
        <h4>Functions ({report.functions.length})</h4>
        {report.functions.length === 0 ? (
          <EmptyState
            title="No functions analysed"
            description="No functions were extracted or scored for this scan."
            headingLevel={4}
          />
        ) : (
          <ul className={styles.functionList}>
            {report.functions.map((fn) => (
              <li key={fn.id} className={styles.functionItem}>
                <div className={styles.functionHead}>
                  <span className={styles.functionName}>
                    {fn.function_name}
                  </span>
                  <span className={styles.functionLocation}>
                    {functionLocation(fn)}
                  </span>
                  {fn.status === "scored" ? (
                    <RiskBandBadge
                      band={fn.risk_band}
                      probability={fn.risk_probability}
                      size="sm"
                    />
                  ) : (
                    <Badge tone="neutral" size="sm">
                      Not scored
                    </Badge>
                  )}
                  <span className={styles.functionLocation}>
                    {fn.status === "scored"
                      ? `Probability ${probabilityText(fn.risk_probability)}`
                      : probabilityText(fn.risk_probability)}
                  </span>
                </div>
                {fn.model_version && (
                  <p className={styles.topNode}>
                    Model: <code>{fn.model_version}</code>
                  </p>
                )}
                {fn.diagnostics.length > 0 && (
                  <ul className={styles.functionDiagList}>
                    {fn.diagnostics.map((diagnostic, index) => (
                      <li key={`${diagnostic.code}-${index}`}>
                        {diagnostic.code}: {diagnostic.message}
                      </li>
                    ))}
                  </ul>
                )}
                {fn.top_nodes.length > 0 && (
                  <ul className={styles.functionDiagList}>
                    {fn.top_nodes.map((node) => (
                      <li key={node.node_id}>
                        <span className={styles.mono}>{node.kind}</span>{" "}
                        <code>{node.text}</code>{" "}
                        <span>(attention {node.attention.toFixed(3)})</span>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className={styles.previewSection}>
        <h4>Methodology</h4>
        <p className={styles.statement}>{report.methodology.statement}</p>
        <dl className={styles.methodologyDetails}>
          <div>
            <dt>Graph mode:</dt>
            <dd>{graphModeLabel(report.methodology.graph_mode)}</dd>
          </div>
          <div>
            <dt>Builder version:</dt>
            <dd className={styles.mono}>
              {report.methodology.builder_version}
            </dd>
          </div>
          <div>
            <dt>Model version:</dt>
            <dd className={styles.mono}>
              {report.methodology.model_version ?? "Not scored"}
            </dd>
          </div>
          <div>
            <dt>Source kind:</dt>
            <dd>{sourceKindLabel(report.scope.source_kind)}</dd>
          </div>
        </dl>
        {report.methodology.limitations.length > 0 && (
          <ul className={styles.limitations}>
            {report.methodology.limitations.map((limitation, index) => (
              <li key={index}>{limitation}</li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
