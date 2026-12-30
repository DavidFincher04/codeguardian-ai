import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { useQuery } from "@tanstack/react-query";

import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  RiskBandBadge,
  Spinner,
} from "@/components/ui";
import { GraphTab } from "@/features/graph/GraphTab";
import { api, queryKeys } from "@/lib/api";
import type {
  Diagnostic,
  FunctionStatus,
  FunctionSummary,
  ScanStatus,
} from "@/lib/api/types";

import {
  DIAGNOSTIC_SEVERITY_LABELS,
  FUNCTION_STATUS_LABELS,
  formatFunctionLines,
  formatLineRange,
  formatRiskPercent,
  formatRiskProbability,
  NODE_KIND_LABELS,
  RISK_BAND_DEMO_CAVEAT,
  summarizeTopNode,
} from "./format";
import styles from "./FunctionsTab.module.css";

export interface FunctionsTabProps {
  scanId: string;
  scanStatus: ScanStatus;
}

function isActiveStatus(status: ScanStatus): boolean {
  return status === "queued" || status === "running";
}

function statusTone(
  status: FunctionStatus,
): "success" | "warning" | "danger" | "neutral" {
  switch (status) {
    case "scored":
      return "success";
    case "skipped":
      return "warning";
    case "failed":
      return "danger";
    default:
      return "neutral";
  }
}

function diagnosticTone(
  severity: Diagnostic["severity"],
): "info" | "warning" | "danger" {
  switch (severity) {
    case "error":
      return "danger";
    case "warning":
      return "warning";
    default:
      return "info";
  }
}

function FunctionDetailPanel({
  scanId,
  fn,
  detailId,
  onClose,
}: {
  scanId: string;
  fn: FunctionSummary;
  detailId: string;
  onClose: () => void;
}) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const titleId = `${useId().replace(/:/g, "")}-function-title`;
  const percent = formatRiskPercent(fn.risk_probability);

  useEffect(() => {
    headingRef.current?.focus();
  }, [fn.id]);

  const handleKeyDown = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      onClose();
    }
  };

  return (
    <Card padding="lg" className={styles.detailCard}>
      <section
        id={detailId}
        aria-labelledby={titleId}
        className={styles.detail}
        onKeyDown={handleKeyDown}
      >
        <header className={styles.detailHeader}>
          <div className={styles.detailTitleGroup}>
            <div className={styles.badgeRow}>
              <Badge tone={statusTone(fn.status)} size="sm">
                {FUNCTION_STATUS_LABELS[fn.status] ?? fn.status}
              </Badge>
              <RiskBandBadge band={fn.risk_band} size="sm" />
            </div>
            <h3
              id={titleId}
              ref={headingRef}
              tabIndex={-1}
              className={styles.detailTitle}
            >
              <code>{fn.function_name}</code>
            </h3>
            <p className={styles.detailMeta}>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>File</span>{" "}
                <code className={styles.monoTag}>{fn.filename}</code>
              </span>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>Lines</span>{" "}
                {formatFunctionLines(fn.start_line, fn.end_line)}
              </span>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>Risk probability</span>{" "}
                <span className={styles.probabilityValue}>
                  {formatRiskProbability(fn.risk_probability)}
                </span>
                {percent && (
                  <span className={styles.probabilityPercent}>
                    ({percent})
                  </span>
                )}
              </span>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>Risk band</span>{" "}
                {fn.risk_band ? (
                  <RiskBandBadge band={fn.risk_band} size="sm" />
                ) : (
                  <span className={styles.muted}>Insufficient evidence</span>
                )}
              </span>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>Model</span>{" "}
                <code className={styles.monoTag}>
                  {fn.model_version ?? "Not scored"}
                </code>
              </span>
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={onClose}
            aria-label="Close function details"
          >
            Close
          </Button>
        </header>

        {fn.status !== "scored" && (
          <Alert
            variant={fn.status === "failed" ? "error" : "warning"}
            title={
              fn.status === "failed"
                ? "Risk scoring failed for this function"
                : "This function was skipped by risk scoring"
            }
          >
            <p className={styles.alertText}>
              {fn.status === "failed"
                ? "No risk score or risk band is available. Review the diagnostics below for details."
                : "No risk score or risk band is available for skipped functions. Review the diagnostics below for details."}
            </p>
          </Alert>
        )}

        <div className={styles.detailGrid}>
          <section
            className={styles.detailSection}
            aria-labelledby={`${titleId}-diagnostics`}
          >
            <h4 id={`${titleId}-diagnostics`} className={styles.sectionTitle}>
              Diagnostics
            </h4>
            {fn.diagnostics.length > 0 ? (
              <ul className={styles.diagnosticList}>
                {fn.diagnostics.map((diagnostic, index) => (
                  <li
                    key={`${diagnostic.code}-${diagnostic.stage}-${index}`}
                    className={styles.diagnosticItem}
                  >
                    <div className={styles.diagnosticHeader}>
                      <Badge
                        tone={diagnosticTone(diagnostic.severity)}
                        size="sm"
                      >
                        {DIAGNOSTIC_SEVERITY_LABELS[diagnostic.severity] ??
                          diagnostic.severity}
                      </Badge>
                      <code className={styles.diagnosticCode}>
                        {diagnostic.code}
                      </code>
                      <span className={styles.diagnosticStage}>
                        {diagnostic.stage}
                      </span>
                    </div>
                    <p className={styles.diagnosticMessage}>
                      {diagnostic.message}
                    </p>
                    {(diagnostic.filename || diagnostic.function_name) && (
                      <p className={styles.diagnosticContext}>
                        {[diagnostic.filename, diagnostic.function_name]
                          .filter(Boolean)
                          .join(" \u00b7 ")}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className={styles.muted}>
                No diagnostics were recorded for this function.
              </p>
            )}
          </section>

          <section
            className={styles.detailSection}
            aria-labelledby={`${titleId}-top-nodes`}
          >
            <h4 id={`${titleId}-top-nodes`} className={styles.sectionTitle}>
              Top attention nodes
            </h4>
            {fn.top_nodes.length > 0 ? (
              <ol className={styles.topNodeList}>
                {fn.top_nodes.map((node) => (
                  <li key={node.node_id} className={styles.topNodeItem}>
                    <div className={styles.topNodeHeader}>
                      <Badge tone="neutral" size="sm">
                        {NODE_KIND_LABELS[node.kind] ?? node.kind}
                      </Badge>
                      <span className={styles.topNodeAttention}>
                        attention {node.attention.toFixed(3)}
                      </span>
                    </div>
                    <pre className={styles.topNodeText}>
                      <code>{node.text}</code>
                    </pre>
                    <p className={styles.topNodeMeta}>
                      {formatLineRange(node.start_line, node.end_line)}
                      {" \u00b7 "}
                      <code>{node.node_id}</code>
                    </p>
                  </li>
                ))}
              </ol>
            ) : (
              <p className={styles.muted}>
                No attention nodes are available for this function.
              </p>
            )}
          </section>
        </div>

        <section
          className={styles.graphSection}
          aria-label={`Function graph for ${fn.function_name}`}
        >
          <GraphTab scanId={scanId} functionId={fn.id} />
        </section>
      </section>
    </Card>
  );
}

export function FunctionsTab({ scanId, scanStatus }: FunctionsTabProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const idPrefix = useId().replace(/:/g, "");
  const detailId = `${idPrefix}-function-detail`;
  const openerRef = useRef<HTMLElement | null>(null);
  const previousSelectedRef = useRef<string | null>(null);

  const active = isActiveStatus(scanStatus);
  const failed = scanStatus === "failed";
  const enabled = !active && !failed && Boolean(scanId);

  const functionsQuery = useQuery({
    queryKey: queryKeys.functions.list(scanId),
    queryFn: () => api.results.functions(scanId),
    enabled,
  });

  const items = functionsQuery.data?.items ?? [];
  const selected = selectedId
    ? items.find((item) => item.id === selectedId) ?? null
    : null;

  useEffect(() => {
    const previous = previousSelectedRef.current;
    previousSelectedRef.current = selectedId;
    if (previous && !selectedId) {
      const opener = openerRef.current;
      openerRef.current = null;
      if (opener && document.contains(opener)) {
        opener.focus();
      }
    }
  }, [selectedId]);

  const openFunction = (id: string, opener: HTMLElement | null) => {
    openerRef.current = opener;
    setSelectedId(id);
  };

  const closeDetail = () => {
    setSelectedId(null);
  };

  if (active) {
    return (
      <div className={styles.tab}>
        <div className={styles.tabHeader}>
          <div>
            <h2 className={styles.tabTitle}>Functions</h2>
            <p className={styles.tabHint}>
              Function-level risk scoring and function graphs for this scan.
            </p>
          </div>
        </div>
        <Card padding="lg" className={styles.stateCard}>
          <Spinner label="Scan in progress" />
          <div>
            <h3 className={styles.stateTitle}>Functions are not ready yet</h3>
            <p className={styles.stateText}>
              This scan is {scanStatus}. Function scoring results will appear
              here automatically once the scan reaches a terminal status.
            </p>
          </div>
        </Card>
      </div>
    );
  }

  if (failed) {
    return (
      <div className={styles.tab}>
        <div className={styles.tabHeader}>
          <div>
            <h2 className={styles.tabTitle}>Functions</h2>
            <p className={styles.tabHint}>
              Function-level risk scoring and function graphs for this scan.
            </p>
          </div>
        </div>
        <EmptyState
          headingLevel={3}
          title="No functions are available"
          description="The scan failed before function results were produced. Review the scan error in the Overview tab or start a new scan."
        />
      </div>
    );
  }

  return (
    <div className={styles.tab}>
      <div className={styles.tabHeader}>
        <div>
          <h2 className={styles.tabTitle}>Functions</h2>
          <p className={styles.tabHint}>
            Function-level risk scoring results. Select a function to inspect
            its diagnostics, top attention nodes and function graph.
          </p>
          <p className={styles.tabHint}>{RISK_BAND_DEMO_CAVEAT}</p>
        </div>
      </div>

      {functionsQuery.isPending ? (
        <Card padding="lg" className={styles.stateCard}>
          <Spinner label="Loading functions" />
          <p>Loading functions...</p>
        </Card>
      ) : functionsQuery.isError ? (
        <ErrorState
          title="Could not load functions"
          error={functionsQuery.error}
          onRetry={() => {
            void functionsQuery.refetch();
          }}
        />
      ) : items.length === 0 ? (
        <EmptyState
          headingLevel={3}
          title="No functions analyzed"
          description="No supported functions were found in the submitted files."
        />
      ) : (
        <>
          <Card padding="none" className={styles.tableCard}>
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <caption className="cg-visually-hidden">
                  Functions analyzed in this scan
                </caption>
                <thead>
                  <tr>
                    <th scope="col">File</th>
                    <th scope="col">Function</th>
                    <th scope="col">Lines</th>
                    <th scope="col">Status</th>
                    <th scope="col">Risk probability</th>
                    <th scope="col">Risk band</th>
                    <th scope="col">Top node</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((fn) => {
                    const isSelected = selected?.id === fn.id;
                    const percent = formatRiskPercent(fn.risk_probability);
                    return (
                      <tr
                        key={fn.id}
                        className={styles.row}
                        data-selected={isSelected ? "true" : undefined}
                        onClick={(event) => {
                          const target = event.target as HTMLElement;
                          if (
                            target.closest(
                              "button, a, input, select, textarea, label",
                            )
                          ) {
                            return;
                          }
                          const opener =
                            event.currentTarget.querySelector<HTMLButtonElement>(
                              "button[data-function-id]",
                            );
                          openFunction(fn.id, opener);
                        }}
                      >
                        <td className={styles.fileCell}>
                          <code>{fn.filename}</code>
                        </td>
                        <td className={styles.nameCell}>
                          <button
                            type="button"
                            data-function-id={fn.id}
                            className={styles.rowButton}
                            aria-expanded={isSelected}
                            aria-controls={isSelected ? detailId : undefined}
                            onClick={(event) => {
                              event.stopPropagation();
                              openFunction(fn.id, event.currentTarget);
                            }}
                          >
                            <code>{fn.function_name}</code>
                          </button>
                        </td>
                        <td className={styles.numericCell}>
                          {formatFunctionLines(fn.start_line, fn.end_line)}
                        </td>
                        <td>
                          <Badge tone={statusTone(fn.status)} size="sm">
                            {FUNCTION_STATUS_LABELS[fn.status] ?? fn.status}
                          </Badge>
                        </td>
                        <td className={styles.numericCell}>
                          {fn.risk_probability !== null ? (
                            <>
                              <span className={styles.probabilityValue}>
                                {formatRiskProbability(fn.risk_probability)}
                              </span>
                              {percent && (
                                <span className={styles.probabilityPercent}>
                                  {percent}
                                </span>
                              )}
                            </>
                          ) : (
                            <span className={styles.muted}>Not scored</span>
                          )}
                        </td>
                        <td>
                          {fn.risk_band ? (
                            <RiskBandBadge band={fn.risk_band} size="sm" />
                          ) : (
                            <span className={styles.muted}>
                              Insufficient evidence
                            </span>
                          )}
                        </td>
                        <td className={styles.topNodeCell}>
                          {summarizeTopNode(fn.top_nodes)}
                          {fn.diagnostics.length > 0 && (
                            <span className={styles.diagnosticCount}>
                              {fn.diagnostics.length}{" "}
                              {fn.diagnostics.length === 1
                                ? "diagnostic"
                                : "diagnostics"}
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          {selectedId && selected && (
            <FunctionDetailPanel
              scanId={scanId}
              fn={selected}
              detailId={detailId}
              onClose={closeDetail}
            />
          )}

          {selectedId && !selected && functionsQuery.isSuccess && (
            <Card padding="lg" className={styles.detailState}>
              <p className={styles.muted}>
                The selected function is no longer listed in this scan.
              </p>
              <Button variant="secondary" size="sm" onClick={closeDetail}>
                Clear selection
              </Button>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
