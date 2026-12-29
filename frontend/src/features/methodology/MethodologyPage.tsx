import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { Badge, Card, EmptyState, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import type {
  GraphMode,
  ModelCard,
  ModelCardResponse,
  RulesSummary,
} from "@/lib/api/types";

import styles from "./MethodologyPage.module.css";

const CAG_CITATION =
  "Nguyen et al., Code Aggregate Graph: Effective Representation for Graph Neural Networks to Detect Vulnerable Code, IEEE Access 2022, DOI 10.1109/ACCESS.2022.3216395";

const SUPPORTED_LANGUAGES = [
  {
    language: "Python",
    analyzer: "Bandit",
    scoring: "Rule-based SAST findings only",
  },
  {
    language: "JavaScript / TypeScript",
    analyzer: "Semgrep OSS local rules",
    scoring: "Rule-based SAST findings only",
  },
  {
    language: "C / C++",
    analyzer: "Semgrep OSS local rules",
    scoring: "SAST findings, plus CAG-style graph and GNN security-defect risk scoring",
  },
] as const;

const PIPELINE_STEP_TITLES = [
  "Intake & validation",
  "Static analysis (SAST)",
  "CAG-style graph",
  "GNN risk scoring",
  "Deterministic explanations & reports",
] as const;

type ModelCardState =
  | { status: "loading" }
  | { status: "ready"; response: ModelCardResponse }
  | { status: "unavailable" };

function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "not available";
  return String(value);
}

function graphModeText(mode: GraphMode | null | undefined): string {
  if (mode === "full") return "full";
  if (mode === "lite") return "lite";
  return "not available";
}

function ruleCountLabel(count: number): string {
  return `${formatNumber(count)} local rule${count === 1 ? "" : "s"}`;
}

export function MethodologyPage() {
  const [cardState, setCardState] = useState<ModelCardState>({
    status: "loading",
  });

  useEffect(() => {
    let cancelled = false;

    api.meta.modelCard().then(
      (response) => {
        if (cancelled) return;
        setCardState({ status: "ready", response });
      },
      () => {
        // Never surface raw transport or server error details on this public
        // page; treat any failure as "not available" and keep the static
        // methodology content.
        if (cancelled) return;
        setCardState({ status: "unavailable" });
      },
    );

    return () => {
      cancelled = true;
    };
  }, []);

  const rulesSummary: RulesSummary | null =
    cardState.status === "ready" ? cardState.response.rules_summary : null;
  const modelCard: ModelCard | null =
    cardState.status === "ready" &&
    cardState.response.available &&
    cardState.response.model_card !== null
      ? cardState.response.model_card
      : null;
  const cardLoading = cardState.status === "loading";
  const modelVersion =
    cardState.status === "ready"
      ? cardState.response.model_version ?? modelCard?.model_version ?? null
      : null;

  return (
    <div className={styles.page}>
      {/* Hero ------------------------------------------------------------ */}
      <header className={styles.hero}>
        <div className={styles.heroBadges}>
          <Badge tone="accent" size="sm">
            Methodology
          </Badge>
          <Badge tone="neutral" size="sm">
            University prototype · v0.1
          </Badge>
        </div>
        <h1 className={styles.heroTitle}>
          <span className={styles.heroKicker}>Methodology</span>
        </h1>
        <p className={styles.heroHeading}>How CodeGuardian AI analyzes code</p>
        <p className={styles.heroLead}>
          CodeGuardian AI is a university prototype for static analysis and
          graph-based risk triage. It combines rule-based SAST findings with a
          statement-level CAG-inspired graph and a graph neural network (GNN)
          for C/C++ functions. Risk labels mean{" "}
          <strong>security-defect risk</strong> — a statistical signal for
          review priority, not a CWE prediction and not proof that a
          vulnerability is exploitable.
        </p>
        <p className={styles.heroNote}>
          Submitted code is never executed or compiled, and explanations are
          generated deterministically from local rules and templates — no LLM
          is called.
        </p>
      </header>

      {/* Pipeline -------------------------------------------------------- */}
      <section
        className={styles.section}
        aria-labelledby="methodology-pipeline-heading"
      >
        <div className={styles.sectionHead}>
          <h2 id="methodology-pipeline-heading" className={styles.sectionTitle}>
            Analysis pipeline
          </h2>
          <p className={styles.sectionLead}>
            Every scan moves through the same deterministic stages. The
            CAG-style graph and GNN risk scoring stages apply to C/C++ only;
            Python, JavaScript/TypeScript and other supported files receive
            rule-based SAST findings and deterministic explanations only.
          </p>
        </div>

        <ol className={styles.pipelineList}>
          <li className={styles.pipelineItem}>
            <span className={styles.stepNumber} aria-hidden="true">
              1
            </span>
            <div className={styles.stepBody}>
              <div className={styles.stepHead}>
                <h3 className={styles.stepTitle}>
                  {PIPELINE_STEP_TITLES[0]}
                </h3>
                <Badge tone="neutral" size="sm">
                  All supported languages
                </Badge>
              </div>
              <p className={styles.stepText}>
                Uploaded files, ZIP archives or pasted code are validated
                against extension, size, count and UTF-8 text limits before any
                analysis starts. Content is treated as untrusted text.
              </p>
            </div>
          </li>

          <li className={styles.pipelineItem}>
            <span className={styles.stepNumber} aria-hidden="true">
              2
            </span>
            <div className={styles.stepBody}>
              <div className={styles.stepHead}>
                <h3 className={styles.stepTitle}>
                  {PIPELINE_STEP_TITLES[1]}
                </h3>
                <Badge tone="neutral" size="sm">
                  Bandit + Semgrep OSS
                </Badge>
              </div>
              <p className={styles.stepText}>
                Bandit analyzes Python files. Semgrep OSS runs locally with
                bundled, original rules for JavaScript/TypeScript and C/C++.
                Findings are normalized with file, line range, rule ID, severity
                and CWE metadata.
              </p>
            </div>
          </li>

          <li className={styles.pipelineItem}>
            <span className={styles.stepNumber} aria-hidden="true">
              3
            </span>
            <div className={styles.stepBody}>
              <div className={styles.stepHead}>
                <h3 className={styles.stepTitle}>
                  {PIPELINE_STEP_TITLES[2]}
                </h3>
                <Badge tone="warning" size="sm">
                  C/C++ only
                </Badge>
              </div>
              <p className={styles.stepText}>
                For C/C++ functions, tree-sitter parses source into a
                statement-level CAG-inspired graph. Nodes represent statements
                and expressions; typed edges capture AST, CFG, PDG/data,
                dominator, post-dominator and control relationships.
              </p>
            </div>
          </li>

          <li className={styles.pipelineItem}>
            <span className={styles.stepNumber} aria-hidden="true">
              4
            </span>
            <div className={styles.stepBody}>
              <div className={styles.stepHead}>
                <h3 className={styles.stepTitle}>
                  {PIPELINE_STEP_TITLES[3]}
                </h3>
                <Badge tone="warning" size="sm">
                  C/C++ only
                </Badge>
              </div>
              <p className={styles.stepText}>
                A pure-PyTorch graph neural network with attention pooling runs
                on CPU to score each C/C++ function. Outputs are a
                security-defect risk probability, a low/medium/high risk band
                and the most attended graph nodes. JavaScript/TypeScript and
                Python files are not scored by the GNN.
              </p>
            </div>
          </li>

          <li className={styles.pipelineItem}>
            <span className={styles.stepNumber} aria-hidden="true">
              5
            </span>
            <div className={styles.stepBody}>
              <div className={styles.stepHead}>
                <h3 className={styles.stepTitle}>
                  {PIPELINE_STEP_TITLES[4]}
                </h3>
                <Badge tone="neutral" size="sm">
                  No LLM calls
                </Badge>
              </div>
              <p className={styles.stepText}>
                Findings receive deterministic, template-based explanations and
                remediation guidance. Results are summarized in the workspace
                and exported as machine-readable JSON reports and server-rendered
                printable HTML reports.
              </p>
            </div>
          </li>
        </ol>

        <div className={styles.citationBox}>
          <h3 className={styles.citationTitle}>Research basis</h3>
          <p className={styles.citationText}>
            The graph representation is inspired by the Code Aggregate Graph
            (CAG) paper:
          </p>
          <p className={styles.citationLine}>{CAG_CITATION}</p>
          <p className={styles.citationNote}>
            CodeGuardian AI implements a statement-level, CAG-inspired graph. It
            is a prototype reimplementation, not the authors&rsquo; original
            system, and its results do not reproduce the paper&rsquo;s
            published numbers.
          </p>
        </div>
      </section>

      {/* What this is / is not ------------------------------------------- */}
      <section
        className={styles.section}
        aria-labelledby="methodology-scope-heading"
      >
        <div className={styles.sectionHead}>
          <h2 id="methodology-scope-heading" className={styles.sectionTitle}>
            What this is — and what it is not
          </h2>
          <p className={styles.sectionLead}>
            The prototype is designed for transparent, educational code review.
            It deliberately keeps its claims narrow.
          </p>
        </div>

        <div className={styles.splitGrid}>
          <Card padding="lg" className={styles.scopeCard}>
            <h3 className={styles.cardTitle}>What this is</h3>
            <ul className={styles.bulletList}>
              <li>
                A university prototype for static analysis, security-defect risk
                triage and deterministic explanations.
              </li>
              <li>
                Rule-based SAST evidence: Bandit for Python and Semgrep OSS with
                bundled local rules for JavaScript/TypeScript and C/C++.
              </li>
              <li>
                Statement-level CAG-inspired graph construction and pure-PyTorch
                CPU GNN scoring with attention pooling for C/C++ functions.
              </li>
              <li>
                A <strong>security-defect risk</strong> signal for C/C++
                functions, reported with risk probabilities and low/medium/high
                bands.
              </li>
              <li>
                Downloadable JSON reports, server-rendered printable HTML, and
                browser Print &rarr; Save as PDF.
              </li>
            </ul>
          </Card>

          <Card padding="lg" className={styles.scopeCard}>
            <h3 className={styles.cardTitle}>What this is not</h3>
            <ul className={styles.bulletList}>
              <li>
                Not a code execution or compilation service — submitted code is
                never run, compiled or built.
              </li>
              <li>
                Not an LLM system: no LLM-generated explanations, summaries or
                chat analysis on scans.
              </li>
              <li>
                Not a CWE-level machine-learning classifier and not an exploit
                proof. A risk band does not mean a vulnerability is reachable or
                exploitable.
              </li>
              <li>
                Not a replacement for professional security review, manual
                auditing or production security decisions.
              </li>
              <li>
                Not validated for production use: dataset provenance, label
                definitions and synthetic/real data caveats are stated in the
                model card below.
              </li>
            </ul>
          </Card>
        </div>

        <Card padding="lg" className={styles.capabilitiesCard}>
          <h3 className={styles.cardTitle}>Supported languages &amp; coverage</h3>
          <div className={styles.tableWrap}>
            <table className={styles.dataTable}>
              <caption className={styles.srOnly}>
                Supported languages, analyzers and ML scoring coverage
              </caption>
              <thead>
                <tr>
                  <th scope="col">Language</th>
                  <th scope="col">Analyzer</th>
                  <th scope="col">ML / GNN scoring</th>
                </tr>
              </thead>
              <tbody>
                {SUPPORTED_LANGUAGES.map((row) => (
                  <tr key={row.language}>
                    <th scope="row">{row.language}</th>
                    <td>{row.analyzer}</td>
                    <td>{row.scoring}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={styles.finePrint}>
            JavaScript, TypeScript and Python receive SAST findings only. The
            CAG-style graph and GNN risk scoring path is C/C++ only.
          </p>
        </Card>
      </section>

      {/* Model card ------------------------------------------------------ */}
      <section
        className={styles.section}
        aria-labelledby="model-card-heading"
        id="model-card"
      >
        <div className={styles.sectionHead}>
          <h2 id="model-card-heading" className={styles.sectionTitle}>
            Model card
          </h2>
          <p className={styles.sectionLead}>
            The model card documents the CAG-GNN model&rsquo;s intended use,
            dataset, graph, training settings, evaluation metrics, limitations
            and citation. Values are shown exactly as published by the
            deployment&rsquo;s API; no metrics are estimated in the browser.
          </p>
        </div>

        {cardLoading && (
          <Card padding="lg">
            <div className={styles.loadingRow} role="status">
              <Spinner size="md" label="Loading model card" />
              <span>Loading model card…</span>
            </div>
          </Card>
        )}

        {!cardLoading && modelCard === null && (
          <Card padding="lg" className={styles.unavailableCard}>
            <EmptyState
              title="Model card not available in this deployment yet"
              description="No model card is published by this deployment. The rule-based SAST analyzers and the methodology above still apply; the active rule summary is shown under Rules & methodology."
              headingLevel={3}
            />
          </Card>
        )}

        {!cardLoading && modelCard !== null && (
          <ModelCardView modelCard={modelCard} modelVersion={modelVersion} />
        )}
      </section>

      {/* Rules & methodology --------------------------------------------- */}
      <section
        className={styles.section}
        aria-labelledby="rules-methodology-heading"
      >
        <div className={styles.sectionHead}>
          <h2 id="rules-methodology-heading" className={styles.sectionTitle}>
            Rules &amp; methodology
          </h2>
          <p className={styles.sectionLead}>
            Rule-based analysis configuration reported by this deployment, with
            links back into the application.
          </p>
        </div>

        <Card padding="lg">
          {rulesSummary !== null ? (
            <RulesSummaryView rules={rulesSummary} />
          ) : cardLoading ? (
            <div className={styles.loadingRow} role="status">
              <Spinner size="sm" label="Loading rules summary" />
              <span>Loading rules summary…</span>
            </div>
          ) : (
            <p className={styles.finePrint}>
              Rules summary is not available in this deployment.
            </p>
          )}

          <nav className={styles.linkRow} aria-label="Methodology page links">
            <Link className={styles.link} to="/">
              Home
            </Link>
            <Link className={styles.link} to="/login">
              Sign in
            </Link>
            <Link className={styles.link} to="/app">
              Dashboard
            </Link>
          </nav>
        </Card>
      </section>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Rules summary
// ---------------------------------------------------------------------------

function RulesSummaryView({ rules }: { rules: RulesSummary }) {
  return (
    <div>
      <h3 className={styles.cardTitle}>Active rule summary</h3>
      <dl className={styles.definitionList}>
        <div className={styles.definitionRow}>
          <dt>Bandit (Python)</dt>
          <dd>
            <Badge
              tone={rules.bandit_enabled ? "success" : "neutral"}
              size="sm"
              dot
            >
              {rules.bandit_enabled ? "Enabled" : "Disabled"}
            </Badge>
          </dd>
        </div>
        <div className={styles.definitionRow}>
          <dt>Semgrep OSS local rules (JS/TS/C/C++)</dt>
          <dd>{ruleCountLabel(rules.semgrep_rule_count)}</dd>
        </div>
      </dl>
      <p className={styles.finePrint}>
        Bandit and Semgrep OSS run locally in the analysis worker. No submitted
        code is executed or compiled.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Model card (all values rendered as text; never HTML)
// ---------------------------------------------------------------------------

interface ModelCardViewProps {
  modelCard: ModelCard;
  modelVersion: string | null;
}

function ModelCardView({ modelCard, modelVersion }: ModelCardViewProps) {
  const { dataset, graph, training, evaluation, citation } = modelCard;
  const { metrics, baseline_majority, ablation_ast_only } = evaluation;
  const confusion = metrics.confusion_matrix;

  return (
    <div className={styles.modelCard}>
      <Card padding="lg">
        <div className={styles.modelHeader}>
          <div>
            <p className={styles.modelVersion}>
              Model version:{" "}
              <code className={styles.mono}>
                {modelVersion ?? modelCard.model_version}
              </code>
            </p>
            <h3 className={styles.modelTitle}>{modelCard.title}</h3>
          </div>
          <Badge tone="accent" size="sm">
            {modelCard.schema_version}
          </Badge>
        </div>
        <p className={styles.modelSummary}>{modelCard.summary}</p>
      </Card>

      <div className={styles.splitGrid}>
        <Card padding="lg">
          <h3 className={styles.cardTitle}>Intended use</h3>
          <p className={styles.cardText}>{modelCard.intended_use}</p>
        </Card>
        <Card padding="lg">
          <h3 className={styles.cardTitle}>Out-of-scope use</h3>
          <p className={styles.cardText}>{modelCard.out_of_scope_use}</p>
        </Card>
      </div>

      <Card padding="lg">
        <h3 className={styles.cardTitle}>Dataset</h3>
        <dl className={styles.definitionList}>
          <div className={styles.definitionRow}>
            <dt>Name</dt>
            <dd>{dataset.name}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Source</dt>
            <dd>{dataset.source}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Licence</dt>
            <dd>{dataset.license}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Label definition</dt>
            <dd>{dataset.label_definition}</dd>
          </div>
        </dl>

        <h4 className={styles.subheading}>Dataset counts</h4>
        <dl className={styles.countsGrid}>
          <div>
            <dt>Raw</dt>
            <dd>{formatNumber(dataset.counts.raw)}</dd>
          </div>
          <div>
            <dt>Deduped</dt>
            <dd>{formatNumber(dataset.counts.deduped)}</dd>
          </div>
          <div>
            <dt>Eligible</dt>
            <dd>{formatNumber(dataset.counts.eligible)}</dd>
          </div>
          <div>
            <dt>Skipped</dt>
            <dd>{formatNumber(dataset.counts.skipped)}</dd>
          </div>
          <div>
            <dt>Train</dt>
            <dd>{formatNumber(dataset.counts.train)}</dd>
          </div>
          <div>
            <dt>Validation</dt>
            <dd>{formatNumber(dataset.counts.validation)}</dd>
          </div>
          <div>
            <dt>Test</dt>
            <dd>{formatNumber(dataset.counts.test)}</dd>
          </div>
        </dl>

        <p className={styles.caveat}>
          <strong>Caveat:</strong> {dataset.caveat}
        </p>
      </Card>

      <Card padding="lg">
        <h3 className={styles.cardTitle}>Graph</h3>
        <dl className={styles.definitionList}>
          <div className={styles.definitionRow}>
            <dt>Graph mode</dt>
            <dd>{graphModeText(graph.mode)}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Builder version</dt>
            <dd className={styles.mono}>{graph.builder_version}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Node kinds</dt>
            <dd>
              {graph.node_kinds.length > 0 ? (
                <ul className={styles.chipList}>
                  {graph.node_kinds.map((kind) => (
                    <li key={kind} className={styles.chip}>
                      <code>{kind}</code>
                    </li>
                  ))}
                </ul>
              ) : (
                "None listed"
              )}
            </dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Edge types</dt>
            <dd>
              {graph.edge_types.length > 0 ? (
                <ul className={styles.chipList}>
                  {graph.edge_types.map((edge) => (
                    <li key={edge} className={styles.chip}>
                      <code>{edge}</code>
                    </li>
                  ))}
                </ul>
              ) : (
                "None listed"
              )}
            </dd>
          </div>
        </dl>
        <p className={styles.caveat}>
          <strong>Caveat:</strong> {graph.caveat}
        </p>
      </Card>

      <Card padding="lg">
        <h3 className={styles.cardTitle}>Training summary</h3>
        <dl className={styles.definitionList}>
          <div className={styles.definitionRow}>
            <dt>Seed</dt>
            <dd>{formatNumber(training.seed)}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Epochs</dt>
            <dd>{formatNumber(training.epochs)}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Batch size</dt>
            <dd>{formatNumber(training.batch_size)}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Learning rate</dt>
            <dd>{formatNumber(training.learning_rate)}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Parameters</dt>
            <dd>{formatNumber(training.parameters)}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Hardware</dt>
            <dd>{training.hardware}</dd>
          </div>
          <div className={styles.definitionRow}>
            <dt>Selected threshold</dt>
            <dd>{formatNumber(training.selected_threshold)}</dd>
          </div>
        </dl>
      </Card>

      <Card padding="lg">
        <h3 className={styles.cardTitle}>Evaluation</h3>

        <h4 className={styles.subheading}>
          Metrics ({evaluation.split} split)
        </h4>
        <div className={styles.tableWrap}>
          <table className={styles.dataTable}>
            <caption className={styles.srOnly}>
              Evaluation metrics on the {evaluation.split} split
            </caption>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Value</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">Accuracy</th>
                <td>{formatNumber(metrics.accuracy)}</td>
              </tr>
              <tr>
                <th scope="row">Precision</th>
                <td>{formatNumber(metrics.precision)}</td>
              </tr>
              <tr>
                <th scope="row">Recall</th>
                <td>{formatNumber(metrics.recall)}</td>
              </tr>
              <tr>
                <th scope="row">F1</th>
                <td>{formatNumber(metrics.f1)}</td>
              </tr>
              <tr>
                <th scope="row">ROC-AUC</th>
                <td>{formatNumber(metrics.roc_auc)}</td>
              </tr>
              <tr>
                <th scope="row">PR-AUC</th>
                <td>{formatNumber(metrics.pr_auc)}</td>
              </tr>
              <tr>
                <th scope="row">Brier score</th>
                <td>{formatNumber(metrics.brier)}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <h4 className={styles.subheading}>Confusion matrix</h4>
        <div className={styles.tableWrap}>
          <table className={styles.dataTable}>
            <caption className={styles.srOnly}>
              Confusion matrix counts on the {evaluation.split} split
            </caption>
            <thead>
              <tr>
                <th scope="col">Outcome</th>
                <th scope="col">Count</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th scope="row">True negative (TN)</th>
                <td>{formatNumber(confusion.tn)}</td>
              </tr>
              <tr>
                <th scope="row">False positive (FP)</th>
                <td>{formatNumber(confusion.fp)}</td>
              </tr>
              <tr>
                <th scope="row">False negative (FN)</th>
                <td>{formatNumber(confusion.fn)}</td>
              </tr>
              <tr>
                <th scope="row">True positive (TP)</th>
                <td>{formatNumber(confusion.tp)}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <h4 className={styles.subheading}>Majority-class baseline</h4>
        <dl className={styles.inlineStats}>
          <div>
            <dt>Accuracy</dt>
            <dd>{formatNumber(baseline_majority.accuracy)}</dd>
          </div>
          <div>
            <dt>F1</dt>
            <dd>{formatNumber(baseline_majority.f1)}</dd>
          </div>
        </dl>

        <h4 className={styles.subheading}>AST-only ablation</h4>
        {ablation_ast_only === null ? (
          <p className={styles.cardText}>not run</p>
        ) : (
          <dl className={styles.inlineStats}>
            <div>
              <dt>Accuracy</dt>
              <dd>{formatNumber(ablation_ast_only.accuracy)}</dd>
            </div>
            <div>
              <dt>F1</dt>
              <dd>{formatNumber(ablation_ast_only.f1)}</dd>
            </div>
            <div>
              <dt>ROC-AUC</dt>
              <dd>{formatNumber(ablation_ast_only.roc_auc)}</dd>
            </div>
          </dl>
        )}
      </Card>

      <Card padding="lg">
        <h3 className={styles.cardTitle}>Limitations</h3>
        {modelCard.limitations.length > 0 ? (
          <ul className={styles.bulletList}>
            {modelCard.limitations.map((limitation, index) => (
              <li key={index}>{limitation}</li>
            ))}
          </ul>
        ) : (
          <p className={styles.cardText}>No limitations were listed.</p>
        )}
      </Card>

      <Card padding="lg">
        <h3 className={styles.cardTitle}>Citation</h3>
        <p className={styles.cardText}>{citation.paper}</p>
        <p className={styles.citationDoi}>DOI: {citation.doi}</p>
      </Card>
    </div>
  );
}
