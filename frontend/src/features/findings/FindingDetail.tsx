import {
  useEffect,
  useId,
  useRef,
  type KeyboardEvent,
} from "react";

import {
  Badge,
  Button,
  Card,
  ConfidenceBadge,
  SeverityBadge,
} from "@/components/ui";
import type { Finding } from "@/lib/api/types";

import { CodeViewer } from "./CodeViewer";
import {
  formatFileLocation,
  formatLineRange,
  formatMetadataValue,
  SOURCE_LABELS,
} from "./format";
import styles from "./FindingDetail.module.css";

export interface FindingDetailProps {
  finding: Finding;
  scanId: string;
  detailId: string;
  onClose: () => void;
}

export function FindingDetail({
  finding,
  scanId,
  detailId,
  onClose,
}: FindingDetailProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const headingId = `${useId().replace(/:/g, "")}-finding-title`;
  const metadata = Object.entries(finding.metadata ?? {});

  useEffect(() => {
    headingRef.current?.focus();
  }, [finding.id]);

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
        aria-labelledby={headingId}
        className={styles.detail}
        onKeyDown={handleKeyDown}
      >
        <header className={styles.detailHeader}>
          <div className={styles.detailTitleGroup}>
            <div className={styles.badgeRow}>
              <SeverityBadge severity={finding.severity} size="sm" />
              <Badge
                tone={finding.source === "bandit" ? "warning" : "info"}
                size="sm"
              >
                {SOURCE_LABELS[finding.source] ?? finding.source}
              </Badge>
              {finding.confidence !== null && (
                <ConfidenceBadge confidence={finding.confidence} size="sm" />
              )}
              {finding.cwe && (
                <code className={styles.cweTag}>{finding.cwe}</code>
              )}
            </div>
            <h3
              id={headingId}
              ref={headingRef}
              tabIndex={-1}
              className={styles.detailTitle}
            >
              {finding.title}
            </h3>
            <p className={styles.detailMeta}>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>Rule</span>{" "}
                <code className={styles.monoTag}>{finding.rule_id}</code>
              </span>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>File</span>{" "}
                <code className={styles.monoTag}>
                  {formatFileLocation(finding.filename, finding.start_line)}
                </code>
              </span>
              <span className={styles.metaItem}>
                <span className={styles.metaLabel}>Lines</span>{" "}
                {formatLineRange(finding.start_line, finding.end_line)}
              </span>
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={onClose}
            aria-label="Close finding details"
          >
            Close
          </Button>
        </header>

        <div className={styles.detailLayout}>
          <div className={styles.detailBody}>
            <section
              className={styles.detailSection}
              aria-labelledby={`${headingId}-message`}
            >
              <h4 id={`${headingId}-message`} className={styles.sectionTitle}>
                Message
              </h4>
              <p className={styles.prose}>{finding.message}</p>
            </section>

            <section
              className={styles.detailSection}
              aria-labelledby={`${headingId}-explanation`}
            >
              <h4
                id={`${headingId}-explanation`}
                className={styles.sectionTitle}
              >
                Explanation
              </h4>
              <p className={styles.prose}>{finding.explanation}</p>
            </section>

            <section
              className={styles.detailSection}
              aria-labelledby={`${headingId}-remediation`}
            >
              <h4
                id={`${headingId}-remediation`}
                className={styles.sectionTitle}
              >
                Remediation
              </h4>
              <p className={styles.prose}>{finding.remediation}</p>
            </section>

            {finding.evidence !== null && finding.evidence.trim() !== "" && (
              <section
                className={styles.detailSection}
                aria-labelledby={`${headingId}-evidence`}
              >
                <h4
                  id={`${headingId}-evidence`}
                  className={styles.sectionTitle}
                >
                  Evidence
                </h4>
                <pre className={styles.evidence}>
                  <code>{finding.evidence}</code>
                </pre>
              </section>
            )}

            <section
              className={styles.detailSection}
              aria-labelledby={`${headingId}-metadata`}
            >
              <h4
                id={`${headingId}-metadata`}
                className={styles.sectionTitle}
              >
                Metadata
              </h4>
              {metadata.length > 0 ? (
                <dl className={styles.metadata}>
                  {metadata.map(([key, value]) => (
                    <div key={key} className={styles.metadataRow}>
                      <dt className={styles.metadataKey}>{key}</dt>
                      <dd className={styles.metadataValue}>
                        <code>{formatMetadataValue(value)}</code>
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className={styles.muted}>No metadata is recorded.</p>
              )}
            </section>
          </div>

          <div className={styles.codeColumn}>
            <CodeViewer
              scanId={scanId}
              fileId={finding.file_id}
              filename={finding.filename}
              language={finding.language}
              startLine={finding.start_line}
              endLine={finding.end_line}
            />
          </div>
        </div>
      </section>
    </Card>
  );
}
