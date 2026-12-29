import { useEffect, useId, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";

import {
  Alert,
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  SeverityBadge,
  Spinner,
} from "@/components/ui";
import { api, queryKeys, type FindingListParams } from "@/lib/api";
import type {
  Finding,
  FindingSource,
  Language,
  ScanFileInfo,
  ScanStatus,
  Severity,
} from "@/lib/api/types";

import { FindingDetail } from "./FindingDetail";
import {
  formatFileLocation,
  LANGUAGE_LABELS,
  LANGUAGE_ORDER,
  SEVERITY_LABELS,
  SEVERITY_ORDER,
  SOURCE_LABELS,
  SOURCE_ORDER,
} from "./format";
import styles from "./FindingsTab.module.css";

const PAGE_SIZE = 20;
const LOOKUP_LIMIT = 100;

const EMPTY_ITEMS: Finding[] = [];

interface FilterState {
  severity: Severity | "";
  source: FindingSource | "";
  language: Language | "";
  cwe: string;
  fileId: string;
}

const EMPTY_FILTERS: FilterState = {
  severity: "",
  source: "",
  language: "",
  cwe: "",
  fileId: "",
};

export interface FindingsTabProps {
  scanId: string;
  scanStatus: ScanStatus;
  files: ScanFileInfo[];
  /** CWE identifiers suggested from the scan summary, used for the CWE filter. */
  topCwes?: string[];
}

function isActiveStatus(status: ScanStatus): boolean {
  return status === "queued" || status === "running";
}

export function FindingsTab({
  scanId,
  scanStatus,
  files,
  topCwes = [],
}: FindingsTabProps) {
  const [searchParams, setSearchParams] = useSearchParams();
  const [filters, setFilters] = useState<FilterState>(EMPTY_FILTERS);
  const [offset, setOffset] = useState(0);
  const idPrefix = useId().replace(/:/g, "");
  const detailId = `${idPrefix}-finding-detail`;
  const openerRef = useRef<HTMLElement | null>(null);

  const active = isActiveStatus(scanStatus);
  const failed = scanStatus === "failed";
  const enabled = !active && !failed && Boolean(scanId);

  const queryParams = useMemo<FindingListParams>(() => {
    const params: FindingListParams = { limit: PAGE_SIZE, offset };
    if (filters.severity) params.severity = filters.severity;
    if (filters.source) params.source = filters.source;
    if (filters.language) params.language = filters.language;
    if (filters.cwe) params.cwe = filters.cwe;
    if (filters.fileId) params.file_id = filters.fileId;
    return params;
  }, [filters, offset]);

  const findingsQuery = useQuery({
    queryKey: queryKeys.findings.list(scanId, queryParams),
    queryFn: () => api.results.findings(scanId, queryParams),
    enabled,
    placeholderData: (previous) => previous,
  });

  const selectedId = searchParams.get("finding");
  const page = findingsQuery.data;
  const items = page?.items ?? EMPTY_ITEMS;
  const selectedInPage = selectedId
    ? items.find((finding) => finding.id === selectedId)
    : undefined;

  const lookupEnabled =
    Boolean(selectedId) &&
    enabled &&
    findingsQuery.isSuccess &&
    !selectedInPage;

  const lookupQuery = useQuery({
    queryKey: queryKeys.findings.list(scanId, {
      limit: LOOKUP_LIMIT,
      offset: 0,
    }),
    queryFn: () =>
      api.results.findings(scanId, { limit: LOOKUP_LIMIT, offset: 0 }),
    enabled: lookupEnabled,
  });

  const selectedFinding =
    selectedInPage ??
    (selectedId
      ? lookupQuery.data?.items.find((finding) => finding.id === selectedId) ??
        null
      : null);

  const missingDetail = useRef<HTMLElement | null>(null);

  const previousSelectedIdRef = useRef<string | null>(selectedId);
  useEffect(() => {
    const previous = previousSelectedIdRef.current;
    previousSelectedIdRef.current = selectedId;
    if (previous && !selectedId) {
      const opener = openerRef.current;
      openerRef.current = null;
      if (opener && document.contains(opener)) {
        opener.focus();
      }
    }
  }, [selectedId]);

  const hasActiveFilters = Object.values(filters).some((value) => value !== "");
  const trimmedCwe = filters.cwe.trim();

  const cweOptions = useMemo(() => {
    const values = new Set<string>();
    for (const cwe of topCwes) {
      if (cwe) values.add(cwe);
    }
    for (const finding of items) {
      if (finding.cwe) values.add(finding.cwe);
    }
    if (trimmedCwe) values.add(trimmedCwe);
    return Array.from(values).sort();
  }, [items, topCwes, trimmedCwe]);

  const setSearchWithoutFinding = (replace = true) => {
    if (!searchParams.has("finding")) {
      return;
    }
    const next = new URLSearchParams(searchParams);
    next.delete("finding");
    if (!next.get("tab")) {
      next.set("tab", "findings");
    }
    setSearchParams(next, { replace });
  };

  const openFinding = (id: string, opener: HTMLElement | null) => {
    openerRef.current = opener;
    const next = new URLSearchParams(searchParams);
    next.set("tab", "findings");
    next.set("finding", id);
    setSearchParams(next);
  };

  const closeDetail = () => {
    setSearchWithoutFinding(true);
  };

  const updateFilter = <K extends keyof FilterState>(
    key: K,
    value: FilterState[K],
  ) => {
    setFilters((previous) => ({ ...previous, [key]: value }));
    setOffset(0);
    setSearchWithoutFinding(true);
  };

  const clearFilters = () => {
    setFilters(EMPTY_FILTERS);
    setOffset(0);
    setSearchWithoutFinding(true);
  };

  const changePage = (nextOffset: number) => {
    setOffset(Math.max(0, nextOffset));
    setSearchWithoutFinding(true);
  };

  const detailLoading =
    Boolean(selectedId) &&
    !selectedFinding &&
    (findingsQuery.isPending ||
      (lookupEnabled && (lookupQuery.isPending || lookupQuery.isFetching)));

  const detailLookupError =
    Boolean(selectedId) &&
    !selectedFinding &&
    lookupEnabled &&
    lookupQuery.isError;

  const detailMissing =
    Boolean(selectedId) &&
    !selectedFinding &&
    !detailLoading &&
    !detailLookupError;

  const renderDetailRegion = () => {
    if (!selectedId) {
      return null;
    }
    if (selectedFinding) {
      return (
        <FindingDetail
          finding={selectedFinding}
          scanId={scanId}
          detailId={detailId}
          onClose={closeDetail}
        />
      );
    }
    if (detailLoading) {
      return (
        <Card padding="lg" className={styles.detailState} aria-busy="true">
          <Spinner size="sm" label="Loading finding details" />
          <p>Loading finding details...</p>
        </Card>
      );
    }
    if (detailLookupError) {
      return (
        <ErrorState
          title="Could not load the linked finding"
          error={lookupQuery.error}
          onRetry={() => {
            void lookupQuery.refetch();
          }}
        />
      );
    }
    if (detailMissing) {
      return (
        <Card padding="lg" className={styles.detailMissing}>
          <section
            ref={missingDetail}
            aria-label="Finding detail"
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.preventDefault();
                event.stopPropagation();
                closeDetail();
              }
            }}
          >
            <Alert variant="warning" title="Finding not available">
              <p className={styles.alertText}>
                This finding could not be found in this scan. It may have been
                removed or the link may be incorrect.
              </p>
              <div className={styles.alertAction}>
                <Button variant="secondary" size="sm" onClick={closeDetail}>
                  Close
                </Button>
              </div>
            </Alert>
          </section>
        </Card>
      );
    }
    return null;
  };

  if (active) {
    return (
      <div className={styles.tab}>
        <div className={styles.tabHeader}>
          <div>
            <h2 className={styles.tabTitle}>Findings</h2>
            <p className={styles.tabHint}>
              Static analysis findings for this scan.
            </p>
          </div>
        </div>
        <Card padding="lg" className={styles.stateCard}>
          <Spinner label="Scan in progress" />
          <div>
            <h3 className={styles.stateTitle}>Findings are not ready yet</h3>
            <p className={styles.stateText}>
              This scan is {scanStatus}. Findings will appear here automatically
              once the scan reaches a terminal status.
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
            <h2 className={styles.tabTitle}>Findings</h2>
            <p className={styles.tabHint}>
              Static analysis findings for this scan.
            </p>
          </div>
        </div>
        <EmptyState
          headingLevel={3}
          title="No findings are available"
          description="The scan failed before results were produced. Review the scan error in the Overview tab or start a new scan."
        />
      </div>
    );
  }

  const total = page?.total ?? 0;
  const limit = page?.limit ?? PAGE_SIZE;
  const pageOffset = page?.offset ?? offset;
  const rangeStart = total === 0 ? 0 : pageOffset + 1;
  const rangeEnd = Math.min(pageOffset + items.length, total);
  const hasNext = pageOffset + limit < total;
  const hasPrevious = pageOffset > 0;

  const detailRegion = renderDetailRegion();

  return (
    <div className={styles.tab}>
      <div className={styles.tabHeader}>
        <div>
          <h2 className={styles.tabTitle}>Findings</h2>
          <p className={styles.tabHint}>
            Static analysis findings for this scan. Select a finding to see its
            details and highlighted source code.
          </p>
        </div>
        {hasActiveFilters && (
          <Button variant="secondary" size="sm" onClick={clearFilters}>
            Clear filters
          </Button>
        )}
      </div>

      <Card padding="md">
        <div
          className={styles.filters}
          role="group"
          aria-label="Filter findings"
        >
          <div className={styles.filterField}>
            <label
              className={styles.filterLabel}
              htmlFor={`${idPrefix}-severity`}
            >
              Severity
            </label>
            <select
              id={`${idPrefix}-severity`}
              className={styles.select}
              value={filters.severity}
              onChange={(event) =>
                updateFilter("severity", event.target.value as Severity | "")
              }
            >
              <option value="">All severities</option>
              {SEVERITY_ORDER.map((severity) => (
                <option key={severity} value={severity}>
                  {SEVERITY_LABELS[severity]}
                </option>
              ))}
            </select>
          </div>

          <div className={styles.filterField}>
            <label
              className={styles.filterLabel}
              htmlFor={`${idPrefix}-source`}
            >
              Source
            </label>
            <select
              id={`${idPrefix}-source`}
              className={styles.select}
              value={filters.source}
              onChange={(event) =>
                updateFilter("source", event.target.value as FindingSource | "")
              }
            >
              <option value="">All sources</option>
              {SOURCE_ORDER.map((source) => (
                <option key={source} value={source}>
                  {SOURCE_LABELS[source]}
                </option>
              ))}
            </select>
          </div>

          <div className={styles.filterField}>
            <label
              className={styles.filterLabel}
              htmlFor={`${idPrefix}-language`}
            >
              Language
            </label>
            <select
              id={`${idPrefix}-language`}
              className={styles.select}
              value={filters.language}
              onChange={(event) =>
                updateFilter("language", event.target.value as Language | "")
              }
            >
              <option value="">All languages</option>
              {LANGUAGE_ORDER.map((language) => (
                <option key={language} value={language}>
                  {LANGUAGE_LABELS[language]}
                </option>
              ))}
            </select>
          </div>

          <div className={styles.filterField}>
            <label className={styles.filterLabel} htmlFor={`${idPrefix}-cwe`}>
              CWE
            </label>
            <select
              id={`${idPrefix}-cwe`}
              className={styles.select}
              value={filters.cwe}
              onChange={(event) => updateFilter("cwe", event.target.value)}
            >
              <option value="">All CWEs</option>
              {cweOptions.map((cwe) => (
                <option key={cwe} value={cwe}>
                  {cwe}
                </option>
              ))}
            </select>
          </div>

          <div className={styles.filterField}>
            <label className={styles.filterLabel} htmlFor={`${idPrefix}-file`}>
              File
            </label>
            <select
              id={`${idPrefix}-file`}
              className={styles.select}
              value={filters.fileId}
              onChange={(event) => updateFilter("fileId", event.target.value)}
            >
              <option value="">All files</option>
              {files.map((file) => (
                <option key={file.id} value={file.id}>
                  {file.filename}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Card>

      {detailRegion}

      {findingsQuery.isPending ? (
        <Card padding="lg" className={styles.stateCard}>
          <Spinner label="Loading findings" />
          <p>Loading findings...</p>
        </Card>
      ) : findingsQuery.isError ? (
        <ErrorState
          title="Could not load findings"
          error={findingsQuery.error}
          onRetry={() => {
            void findingsQuery.refetch();
          }}
        />
      ) : total === 0 ? (
        hasActiveFilters ? (
          <EmptyState
            headingLevel={3}
            title="No findings match these filters"
            description="Try changing or clearing the severity, source, language, CWE or file filters."
          />
        ) : (
          <EmptyState
            headingLevel={3}
            title="No findings reported"
            description="Static analysis did not report any findings for this scan."
          />
        )
      ) : (
        <>
          <Card padding="none" className={styles.tableCard}>
            <div className={styles.tableWrap}>
              <table className={styles.table}>
                <caption className="cg-visually-hidden">
                  Findings for this scan
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Severity</th>
                    <th scope="col">Finding</th>
                    <th scope="col">Rule</th>
                    <th scope="col">Location</th>
                    <th scope="col">CWE</th>
                    <th scope="col">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((finding) => {
                    const isSelected = selectedFinding?.id === finding.id;
                    return (
                      <tr
                        key={finding.id}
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
                              "button[data-finding-id]",
                            );
                          openFinding(finding.id, opener);
                        }}
                      >
                        <td className={styles.severityCell}>
                          <SeverityBadge severity={finding.severity} size="sm" />
                        </td>
                        <td className={styles.titleCell}>
                          <button
                            type="button"
                            data-finding-id={finding.id}
                            className={styles.rowButton}
                            aria-expanded={isSelected}
                            aria-controls={isSelected ? detailId : undefined}
                            onClick={(event) => {
                              event.stopPropagation();
                              openFinding(finding.id, event.currentTarget);
                            }}
                          >
                            {finding.title}
                          </button>
                        </td>
                        <td>
                          <code className={styles.ruleId}>
                            {finding.rule_id}
                          </code>
                        </td>
                        <td className={styles.locationCell}>
                          <code>
                            {formatFileLocation(
                              finding.filename,
                              finding.start_line,
                            )}
                          </code>
                        </td>
                        <td>
                          {finding.cwe ? (
                            <code className={styles.cweTag}>{finding.cwe}</code>
                          ) : (
                            <span
                              className={styles.muted}
                              aria-label="No CWE"
                            >
                              {"\u2014"}
                            </span>
                          )}
                        </td>
                        <td>
                          <Badge
                            tone={
                              finding.source === "bandit" ? "warning" : "info"
                            }
                            size="sm"
                          >
                            {SOURCE_LABELS[finding.source] ?? finding.source}
                          </Badge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Card>

          <div className={styles.pagination}>
            <p className={styles.range} aria-live="polite">
              Showing {rangeStart}
              {"\u2013"}
              {rangeEnd} of {total} findings
            </p>
            <div className={styles.paginationButtons}>
              <Button
                variant="secondary"
                size="sm"
                disabled={!hasPrevious}
                onClick={() => changePage(pageOffset - limit)}
              >
                Previous page
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={!hasNext}
                onClick={() => changePage(pageOffset + limit)}
              >
                Next page
              </Button>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
