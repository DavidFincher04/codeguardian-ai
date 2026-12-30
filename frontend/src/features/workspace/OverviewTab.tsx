import {
  Alert,
  Badge,
  Card,
  RiskBandBadge,
  SeverityBadge,
} from "@/components/ui";
import type {
  DiagnosticSeverity,
  FindingSource,
  Language,
  RiskBand,
  ScanDetail,
  Severity,
} from "@/lib/api/types";

import { formatBytes } from "./format";
import overviewStyles from "./OverviewTab.module.css";

const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];
const SOURCE_ORDER: FindingSource[] = ["bandit", "semgrep"];
const RISK_BAND_ORDER: RiskBand[] = ["low", "medium", "high"];

const SOURCE_LABELS: Record<FindingSource, string> = {
  bandit: "Bandit",
  semgrep: "Semgrep",
};

const LANGUAGE_LABELS: Record<Language, string> = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  c: "C",
  cpp: "C++",
};

function diagnosticTone(
  severity: DiagnosticSeverity,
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

function StatCard({
  label,
  value,
  detail,
}: {
  label: string;
  value: string | number;
  detail?: string;
}) {
  return (
    <Card padding="md" className={overviewStyles.statCard}>
      <p className={overviewStyles.statLabel}>{label}</p>
      <p className={overviewStyles.statValue}>{value}</p>
      {detail && <p className={overviewStyles.statDetail}>{detail}</p>}
    </Card>
  );
}

function formatGraphMode(scan: ScanDetail): string {
  return scan.summary.graph_mode === "full" ? "Full" : "Lite";
}

export function OverviewTab({ scan }: { scan: ScanDetail }) {
  const { summary, files } = scan;
  const languageEntries = Object.entries(summary.findings_by_language).filter(
    (entry): entry is [Language, number] =>
      typeof entry[1] === "number" && entry[1] > 0,
  );

  return (
    <div className={overviewStyles.overview}>
      <section aria-labelledby="scan-summary-heading">
        <div className={overviewStyles.sectionHeading}>
          <h2 id="scan-summary-heading" className={overviewStyles.sectionTitle}>
            Scan summary
          </h2>
          <p className={overviewStyles.sectionHint}>
            Aggregated results for this scan.
          </p>
        </div>
        <div className={overviewStyles.statGrid}>
          <StatCard
            label="Files scanned"
            value={`${summary.files_scanned} / ${summary.files_total}`}
            detail={
              summary.files_skipped > 0
                ? `${summary.files_skipped} skipped`
                : "No files skipped"
            }
          />
          <StatCard
            label="Findings"
            value={summary.findings_total}
            detail={
              summary.findings_capped
                ? "Result list capped"
                : "Across all severities"
            }
          />
          <StatCard
            label="Functions scored"
            value={`${summary.functions_scored} / ${summary.functions_total}`}
            detail={`${summary.functions_skipped} skipped, ${summary.functions_failed} failed`}
          />
          <StatCard
            label="Graph mode"
            value={formatGraphMode(scan)}
            detail={
              summary.graph_mode === "full"
                ? "Includes all CAG edge types"
                : "Lite graph omits data edges"
            }
          />
        </div>
        {summary.findings_capped && (
          <Alert
            variant="warning"
            title="Findings list was capped"
            className={overviewStyles.banner}
          >
            The scanner reached its findings limit for this scan, so only the
            highest-priority findings are included. Counts in the summary reflect
            the stored findings.
          </Alert>
        )}
      </section>

      <div className={overviewStyles.gridTwo}>
        <Card padding="lg">
          <h2 className={overviewStyles.panelTitle}>Findings by severity</h2>
          <ul className={overviewStyles.countList}>
            {SEVERITY_ORDER.map((severity) => (
              <li key={severity} className={overviewStyles.countRow}>
                <SeverityBadge severity={severity} size="sm" />
                <span className={overviewStyles.countValue}>
                  {summary.findings_by_severity[severity] ?? 0}
                </span>
              </li>
            ))}
          </ul>
        </Card>

        <Card padding="lg">
          <h2 className={overviewStyles.panelTitle}>Findings by source</h2>
          <ul className={overviewStyles.countList}>
            {SOURCE_ORDER.map((source) => (
              <li key={source} className={overviewStyles.countRow}>
                <Badge tone={source === "bandit" ? "warning" : "info"} size="sm">
                  {SOURCE_LABELS[source]}
                </Badge>
                <span className={overviewStyles.countValue}>
                  {summary.findings_by_source[source] ?? 0}
                </span>
              </li>
            ))}
          </ul>
        </Card>

        <Card padding="lg">
          <h2 className={overviewStyles.panelTitle}>Findings by language</h2>
          {languageEntries.length > 0 ? (
            <ul className={overviewStyles.countList}>
              {languageEntries.map(([language, count]) => (
                <li key={language} className={overviewStyles.countRow}>
                  <span className={overviewStyles.plainLabel}>
                    {LANGUAGE_LABELS[language] ?? language}
                  </span>
                  <span className={overviewStyles.countValue}>{count}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className={overviewStyles.mutedText}>
              No findings have been attributed to a language.
            </p>
          )}
        </Card>

        <Card padding="lg">
          <h2 className={overviewStyles.panelTitle}>Functions by risk band</h2>
          <p className={overviewStyles.mutedText}>
            <strong>Demo signal:</strong> on its held-out test split the
            bundled cag-gnn-v1 model performs near random (ROC-AUC 0.53, 95%
            CI 0.49&ndash;0.57; accuracy 0.51; F1 0.50) and scores below the
            majority-class baseline (accuracy 0.56). Risk bands are not a
            working vulnerability detector.
          </p>
          <ul className={overviewStyles.countList}>
            {RISK_BAND_ORDER.map((band) => (
              <li key={band} className={overviewStyles.countRow}>
                <RiskBandBadge band={band} size="sm" />
                <span className={overviewStyles.countValue}>
                  {summary.functions_by_band[band] ?? 0}
                </span>
              </li>
            ))}
            <li className={overviewStyles.countRow}>
              <RiskBandBadge band={null} size="sm" />
              <span className={overviewStyles.countValue}>
                {(summary.functions_skipped ?? 0) +
                  (summary.functions_failed ?? 0)}
              </span>
            </li>
          </ul>
          <p className={overviewStyles.mutedText}>
            Functions that were skipped or failed scoring are reported as
            insufficient evidence and not scored.
          </p>
        </Card>

        <Card padding="lg">
          <h2 className={overviewStyles.panelTitle}>Top CWEs</h2>
          {summary.top_cwes.length > 0 ? (
            <ol className={overviewStyles.cweList}>
              {summary.top_cwes.map((entry) => (
                <li key={entry.cwe} className={overviewStyles.cweRow}>
                  <code className={overviewStyles.codeTag}>{entry.cwe}</code>
                  <span className={overviewStyles.countValue}>{entry.count}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className={overviewStyles.mutedText}>
              No CWE categories were reported for this scan.
            </p>
          )}
        </Card>

        <Card padding="lg">
          <h2 className={overviewStyles.panelTitle}>
            Diagnostics ({summary.diagnostics.length})
          </h2>
          {summary.diagnostics.length > 0 ? (
            <ul className={overviewStyles.diagnosticList}>
              {summary.diagnostics.map((diagnostic, index) => (
                <li
                  key={`${diagnostic.code}-${diagnostic.stage}-${index}`}
                  className={overviewStyles.diagnosticItem}
                >
                  <div className={overviewStyles.diagnosticHeader}>
                    <Badge
                      tone={diagnosticTone(diagnostic.severity)}
                      size="sm"
                    >
                      {diagnostic.severity}
                    </Badge>
                    <code className={overviewStyles.codeTag}>
                      {diagnostic.code}
                    </code>
                    <span className={overviewStyles.diagnosticStage}>
                      {diagnostic.stage}
                    </span>
                  </div>
                  <p className={overviewStyles.diagnosticMessage}>
                    {diagnostic.message}
                  </p>
                  {(diagnostic.filename || diagnostic.function_name) && (
                    <p className={overviewStyles.diagnosticContext}>
                      {[
                        diagnostic.filename,
                        diagnostic.function_name
                          ? `function ${diagnostic.function_name}`
                          : null,
                      ]
                        .filter(Boolean)
                        .join(" - ")}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className={overviewStyles.mutedText}>
              No diagnostics were reported for this scan.
            </p>
          )}
        </Card>
      </div>

      <Card padding="lg">
        <h2 className={overviewStyles.panelTitle}>Files</h2>
        {files.length > 0 ? (
          <div className={overviewStyles.tableWrap}>
            <table className={overviewStyles.table}>
              <caption className="cg-visually-hidden">
                Files included in this scan
              </caption>
              <thead>
                <tr>
                  <th scope="col">Filename</th>
                  <th scope="col">Language</th>
                  <th scope="col">Size</th>
                  <th scope="col">SHA-256</th>
                </tr>
              </thead>
              <tbody>
                {files.map((file) => (
                  <tr key={file.id}>
                    <td className={overviewStyles.filenameCell}>
                      {file.filename}
                    </td>
                    <td>{LANGUAGE_LABELS[file.language] ?? file.language}</td>
                    <td className={overviewStyles.numericCell}>
                      {formatBytes(file.size_bytes)}
                    </td>
                    <td>
                      <code
                        className={overviewStyles.hash}
                        title={file.sha256}
                      >
                        {file.sha256.length > 16
                          ? `${file.sha256.slice(0, 16)}...`
                          : file.sha256}
                      </code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className={overviewStyles.mutedText}>
            No files are recorded for this scan.
          </p>
        )}
      </Card>

      <Card padding="lg" variant="subtle">
        <h2 className={overviewStyles.panelTitle}>How to read these results</h2>
        <p className={overviewStyles.limitationLead}>
          CAG risk is a function-level security-defect signal, not a specific CWE
          or proof of exploitability.
        </p>
        <p className={overviewStyles.mutedText}>
          Findings come from static analysis tools (Bandit for Python and
          Semgrep OSS rules for JavaScript, TypeScript, C and C++). Submitted
          code is analyzed as text only and is never executed or compiled. The
          graph mode for this scan is{" "}
          <strong>{summary.graph_mode}</strong>.
        </p>
      </Card>
    </div>
  );
}
