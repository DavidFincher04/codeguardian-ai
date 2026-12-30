import { Link } from "react-router-dom";

import {
  Badge,
  ConfidenceBadge,
  RiskBandBadge,
  SeverityBadge,
} from "@/components/ui";
import type {
  Finding,
  FunctionList,
  Page,
  ScanListItem,
} from "@/lib/api/types";

import { RISK_BAND_DEMO_CAVEAT } from "@/features/functions/format";

import findingsFixture from "../../../../fixtures/sample-findings.json";
import functionsFixture from "../../../../fixtures/sample-functions.json";
import scanFixture from "../../../../fixtures/sample-scan.json";

const sampleFindings = (findingsFixture as unknown as Page<Finding>).items;
const sampleFunctions = functionsFixture as unknown as FunctionList;
const sampleScan = scanFixture as unknown as ScanListItem;

const previewFinding = sampleFindings[0];
const previewRiskFunction = sampleFunctions.items.find(
  (fn) => fn.status === "scored" && fn.risk_band === "high",
);
const previewTopNode = previewRiskFunction?.top_nodes[0];

const previewFindings = sampleFindings.slice(0, 4);

function BrandShieldIcon() {
  return (
    <svg
      width="20"
      height="20"
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <path
        d="M12 2.5 4.5 5.5v6.2c0 4.6 3.1 8.5 7.5 9.8 4.4-1.3 7.5-5.2 7.5-9.8V5.5L12 2.5Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M12 8v4.2M12 15.4h.01"
        stroke="currentColor"
        strokeWidth="1.9"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** Public landing page (owner W8). Static fixture preview, no live API calls. */
export function LandingPage() {
  return (
    <>
      <section className="cg-hero" aria-labelledby="hero-title">
        <div className="cg-container cg-hero__grid">
          <div>
            <div className="cg-hero__eyebrow">
              <Badge tone="accent" dot>
                SAST evidence + graph-based risk triage
              </Badge>
            </div>
            <h1 id="hero-title" className="cg-hero__title">
              CodeGuardian{" "}
              <span className="cg-hero__title-accent">AI</span>
            </h1>
            <p className="cg-hero__lead">
              Find risky code paths and see why they matter. CodeGuardian AI
              pairs line-level static analysis findings with a function-level
              risk signal from a CAG-inspired graph neural network, then
              explains the evidence in plain language.
            </p>
            <div className="cg-hero__actions">
              <Link className="cg-btn cg-btn--primary cg-btn--lg" to="/register">
                Create an account
              </Link>
              <Link className="cg-btn cg-btn--secondary cg-btn--lg" to="/login">
                Sign in
              </Link>
              <Link className="cg-hero__text-link" to="/methodology">
                Read the methodology
              </Link>
            </div>
            <ul className="cg-hero__points">
              <li>
                <span className="cg-hero__check" aria-hidden="true">
                  ✓
                </span>
                Python, JavaScript/TypeScript and C/C++
              </li>
              <li>
                <span className="cg-hero__check" aria-hidden="true">
                  ✓
                </span>
                Deterministic explanations
              </li>
              <li>
                <span className="cg-hero__check" aria-hidden="true">
                  ✓
                </span>
                Function-level risk, not exploit proof
              </li>
            </ul>
          </div>

          <div className="cg-hero__preview">
            {previewFinding && (
              <div className="cg-preview-card" aria-label="Sample finding preview">
                <div className="cg-preview-card__bar">
                  <strong>Sample finding</strong>
                  <span>
                    {previewFinding.filename}:{previewFinding.start_line}
                  </span>
                </div>
                <div className="cg-preview-card__body">
                  <div className="cg-preview-finding__head">
                    <h2 className="cg-preview-finding__title">
                      {previewFinding.title}
                    </h2>
                    <SeverityBadge severity={previewFinding.severity} size="sm" />
                  </div>
                  <p className="cg-preview-finding__where">
                    {previewFinding.cwe} · {previewFinding.source} ·{" "}
                    {previewFinding.rule_id}
                  </p>
                  <p className="cg-preview-finding__message">
                    {previewFinding.message}
                  </p>
                  <pre className="cg-code-block">
                    <code>
                      <span className="cg-code-block__line" aria-hidden="true">
                        {previewFinding.start_line}
                      </span>
                      {previewFinding.evidence}
                    </code>
                  </pre>
                </div>
                <div className="cg-preview-card__foot">
                  <ConfidenceBadge
                    confidence={previewFinding.confidence}
                    size="sm"
                  />
                  <Badge tone="neutral" size="sm">
                    Line-level rule evidence
                  </Badge>
                </div>
              </div>
            )}

            {previewRiskFunction && previewRiskFunction.risk_band && (
              <div
                className="cg-preview-risk"
                aria-label="Sample function risk preview"
              >
                <div>
                  <p className="cg-preview-risk__name">
                    {previewRiskFunction.function_name}()
                  </p>
                  <p className="cg-preview-risk__file">
                    {previewRiskFunction.filename}:{previewRiskFunction.start_line}
                    –{previewRiskFunction.end_line}
                  </p>
                </div>
                <RiskBandBadge
                  band={previewRiskFunction.risk_band}
                  probability={previewRiskFunction.risk_probability}
                  size="sm"
                />
                <p className="cg-preview-risk__why">
                  CAG-inspired function-level security-defect risk signal from
                  its statement graph. Demo signal only: near random on the
                  held-out test split (ROC-AUC 0.53, 95% CI 0.49&ndash;0.57).
                </p>
                {previewTopNode && (
                  <p className="cg-preview-risk__attention">
                    Top attention node:{" "}
                    <code>{previewTopNode.text}</code>
                    {previewTopNode.start_line !== null &&
                      ` (line ${previewTopNode.start_line})`}
                  </p>
                )}
              </div>
            )}
            <p className="cg-preview-note">
              Static sample from bundled fixture data — not a live scan.
            </p>
          </div>
        </div>
      </section>

      <section className="cg-boundary" aria-label="Interpretation boundary">
        <div className="cg-container">
          <div className="cg-boundary__inner">
            <span className="cg-boundary__icon" aria-hidden="true">
              <BrandShieldIcon />
            </span>
            <div>
              <h2 className="cg-boundary__title">
                An honest, CAG-inspired prototype
              </h2>
              <p className="cg-boundary__text">
                CodeGuardian AI is a working prototype. Its graph model is
                CAG-inspired and scores a function-level{" "}
                <strong>security-defect risk</strong> over a statement-level
                graph. It is not a CWE-level classifier and its risk score is
                not proof that a vulnerability is exploitable. On its held-out
                test split the bundled CAG-GNN v1 model performs near random
                (ROC-AUC 0.53, 95% CI 0.49&ndash;0.57; accuracy 0.51; F1 0.50)
                and scores below the majority-class baseline (accuracy 0.56),
                so treat risk bands as a demonstration signal rather than a
                working detector. SAST findings remain line-level rule
                evidence, and skipped functions are always shown as
                insufficient evidence and not scored.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section
        className="cg-section cg-section--subtle"
        id="how-it-works"
        aria-labelledby="pipeline-title"
      >
        <div className="cg-container">
          <div className="cg-section__header">
            <p className="cg-section__eyebrow">How it works</p>
            <h2 id="pipeline-title" className="cg-section__title">
              Three layers, each with a clear job
            </h2>
            <p className="cg-section__lead">
              Static analysis says where a rule fired. Graph scoring says which
              functions carry structural risk. The explanation layer ties both
              together without inventing claims.
            </p>
          </div>
          <ol className="cg-pipeline">
            <li className="cg-pipeline__step">
              <div className="cg-pipeline__step-head">
                <span className="cg-pipeline__number" aria-hidden="true">
                  01
                </span>
                <h3>Static analysis (SAST)</h3>
              </div>
              <p>
                Each file is scanned by established open-source analyzers that
                report line-level rule evidence.
              </p>
              <ul className="cg-pipeline__list">
                <li>Bandit rules for Python</li>
                <li>Semgrep rules for JavaScript, TypeScript, C and C++</li>
                <li>CWE tag, severity, confidence, evidence and remediation</li>
              </ul>
              <div className="cg-pipeline__tag">
                output: line-level findings
              </div>
            </li>
            <li className="cg-pipeline__step">
              <div className="cg-pipeline__step-head">
                <span className="cg-pipeline__number" aria-hidden="true">
                  02
                </span>
                <h3>CAG-inspired GNN</h3>
              </div>
              <p>
                Every supported function becomes a statement-level graph that a
                graph neural network turns into a function-level risk signal.
              </p>
              <ul className="cg-pipeline__list">
                <li>
                  Nodes are statements and expressions; edges cover AST, CFG,
                  control, data, dominance and post-dominance
                </li>
                <li>Attention highlights the nodes behind each score</li>
                <li>Unsupported constructs are skipped and reported</li>
              </ul>
              <div className="cg-pipeline__tag">
                output: risk band + attention
              </div>
            </li>
            <li className="cg-pipeline__step">
              <div className="cg-pipeline__step-head">
                <span className="cg-pipeline__number" aria-hidden="true">
                  03
                </span>
                <h3>Deterministic explanations</h3>
              </div>
              <p>
                Findings, risky functions and their evidence are assembled
                into plain-language explanations and a report using fixed
                templates — not free-form generated prose.
              </p>
              <ul className="cg-pipeline__list">
                <li>Explanations stay tied to rule messages and graph nodes</li>
                <li>JSON and printable HTML reports</li>
                <li>Methodology, model version and limitations included</li>
              </ul>
              <div className="cg-pipeline__tag">
                output: report JSON / HTML
              </div>
            </li>
          </ol>
        </div>
      </section>

      <section className="cg-section" aria-labelledby="sample-title">
        <div className="cg-container">
          <div className="cg-section__header">
            <p className="cg-section__eyebrow">Sample scan</p>
            <h2 id="sample-title" className="cg-section__title">
              A worked example, end to end
            </h2>
            <p className="cg-section__lead">
              A bundled five-file scan shows how line-level SAST findings sit
              next to function-level risk bands and a skipped-function
              diagnostic.
            </p>
          </div>

          <div className="cg-sample">
            <div className="cg-sample__panel">
              <div className="cg-sample__panel-head">
                <h3>Sample findings</h3>
                <Badge tone="neutral" size="sm">
                  {sampleFindings.length} findings in fixture
                </Badge>
              </div>
              <div className="cg-sample__stats">
                <div className="cg-sample__stat">
                  <p className="cg-sample__stat-value">
                    {sampleScan.summary.files_scanned}
                  </p>
                  <p className="cg-sample__stat-label">files scanned</p>
                </div>
                <div className="cg-sample__stat">
                  <p className="cg-sample__stat-value">
                    {sampleScan.summary.findings_total}
                  </p>
                  <p className="cg-sample__stat-label">findings</p>
                </div>
                <div className="cg-sample__stat">
                  <p className="cg-sample__stat-value">
                    {sampleScan.summary.functions_scored}/
                    {sampleScan.summary.functions_total}
                  </p>
                  <p className="cg-sample__stat-label">
                    functions scored ({sampleScan.summary.functions_skipped}{" "}
                    skipped)
                  </p>
                </div>
              </div>
              <ul className="cg-finding-list">
                {previewFindings.map((finding) => (
                  <li className="cg-finding-list__item" key={finding.id}>
                    <div className="cg-finding-list__top">
                      <SeverityBadge severity={finding.severity} size="sm" />
                      <p className="cg-finding-list__title">{finding.title}</p>
                      <ConfidenceBadge
                        confidence={finding.confidence}
                        size="sm"
                      />
                    </div>
                    <p className="cg-finding-list__meta">
                      <code>
                        {finding.filename}:{finding.start_line}
                      </code>{" "}
                      · {finding.cwe} · {finding.source} · {finding.rule_id}
                    </p>
                  </li>
                ))}
              </ul>
              <p className="cg-sample__foot">
                Showing 4 of {sampleFindings.length} findings from
                fixtures/sample-findings.json. Severity and confidence come
                directly from the SAST rule that fired.
              </p>
            </div>

            <div className="cg-sample__panel">
              <div className="cg-sample__panel-head">
                <h3>Function risk</h3>
                <Badge tone="neutral" size="sm">
                  Demo signal
                </Badge>
              </div>
              <p className="cg-sample__foot">{RISK_BAND_DEMO_CAVEAT}</p>
              <ul className="cg-risk-list">
                {sampleFunctions.items.map((fn) => (
                  <li
                    key={fn.id}
                    className={`cg-risk-list__item${
                      fn.status === "skipped"
                        ? " cg-risk-list__item--skipped"
                        : ""
                    }`}
                  >
                    <div className="cg-risk-list__row">
                      <p className="cg-risk-list__name">{fn.function_name}()</p>
                      {fn.status === "scored" && fn.risk_band ? (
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
                    </div>
                    <p className="cg-risk-list__meta">
                      {fn.filename}:{fn.start_line}–{fn.end_line}
                      {fn.status === "skipped" && fn.diagnostics[0]
                        ? ` · ${fn.diagnostics[0].message}`
                        : ""}
                    </p>
                  </li>
                ))}
              </ul>
              <p className="cg-sample__foot">
                Function-level security-defect risk from
                fixtures/sample-functions.json. A skipped function is shown
                with its reason, never hidden.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section
        className="cg-section cg-section--subtle"
        aria-labelledby="scope-title"
      >
        <div className="cg-container">
          <div className="cg-section__header">
            <p className="cg-section__eyebrow">Scope</p>
            <h2 id="scope-title" className="cg-section__title">
              What the results mean — and what they do not
            </h2>
            <p className="cg-section__lead">
              Clear boundaries make the output easier to trust and easier to
              act on.
            </p>
          </div>
          <div className="cg-scope-grid">
            <div className="cg-scope-card cg-scope-card--does">
              <h3>What CodeGuardian AI does</h3>
              <ul>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✓
                  </span>
                  <span>
                    Reports line-level SAST findings with the rule, evidence
                    and remediation guidance.
                  </span>
                </li>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✓
                  </span>
                  <span>
                    Scores each function&apos;s statement graph with a
                    CAG-inspired GNN and shows which nodes drew attention.
                  </span>
                </li>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✓
                  </span>
                  <span>
                    Explains findings and risk deterministically and exports
                    JSON or printable HTML reports.
                  </span>
                </li>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✓
                  </span>
                  <span>
                    Surfaces diagnostics and skipped functions so gaps in
                    coverage are visible.
                  </span>
                </li>
              </ul>
            </div>
            <div className="cg-scope-card cg-scope-card--does-not">
              <h3>What it does not claim</h3>
              <ul>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✕
                  </span>
                  <span>
                    It does not assign CWEs to functions — CWE tags come from
                    the SAST rule findings.
                  </span>
                </li>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✕
                  </span>
                  <span>
                    It does not prove that a vulnerability is reachable or
                    exploitable; risk bands are a triage signal.
                  </span>
                </li>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✕
                  </span>
                  <span>
                    It does not replace manual review, threat modeling or
                    professional security testing.
                  </span>
                </li>
                <li>
                  <span className="cg-scope-card__mark" aria-hidden="true">
                    ✕
                  </span>
                  <span>
                    It does not hide model limits: skipped functions and
                    diagnostics appear alongside results.
                  </span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <section className="cg-section" aria-labelledby="languages-title">
        <div className="cg-container">
          <div className="cg-section__header">
            <p className="cg-section__eyebrow">Coverage</p>
            <h2 id="languages-title" className="cg-section__title">
              Supported languages and inputs
            </h2>
            <p className="cg-section__lead">
              Paste a snippet or upload one or more source files. Each language
              is analyzed by its SAST engine and scored by the function graph
              model where the function graph can be built.
            </p>
          </div>
          <div className="cg-languages">
            <div className="cg-language-group">
              <h3>Python</h3>
              <p>Bandit rules for line-level SAST evidence, plus graph scoring.</p>
              <ul className="cg-language-chips">
                <li>
                  <Badge tone="accent">Python</Badge>
                </li>
                <li>
                  <Badge tone="neutral">Bandit</Badge>
                </li>
              </ul>
            </div>
            <div className="cg-language-group">
              <h3>Web languages</h3>
              <p>Semgrep rules for line-level SAST evidence, plus graph scoring.</p>
              <ul className="cg-language-chips">
                <li>
                  <Badge tone="accent">JavaScript</Badge>
                </li>
                <li>
                  <Badge tone="accent">TypeScript</Badge>
                </li>
                <li>
                  <Badge tone="neutral">Semgrep</Badge>
                </li>
              </ul>
            </div>
            <div className="cg-language-group">
              <h3>C and C++</h3>
              <p>Semgrep rules for line-level SAST evidence, plus graph scoring.</p>
              <ul className="cg-language-chips">
                <li>
                  <Badge tone="accent">C</Badge>
                </li>
                <li>
                  <Badge tone="accent">C++</Badge>
                </li>
                <li>
                  <Badge tone="neutral">Semgrep</Badge>
                </li>
              </ul>
            </div>
            <div className="cg-language-group">
              <h3>Inputs</h3>
              <p>
                Paste a single file in the editor or upload a small set of
                source files for one scan.
              </p>
              <ul className="cg-language-chips">
                <li>
                  <Badge tone="neutral">Paste</Badge>
                </li>
                <li>
                  <Badge tone="neutral">Multiple files</Badge>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      <section className="cg-cta" aria-labelledby="cta-title">
        <div className="cg-container">
          <div className="cg-cta__inner">
            <div>
              <h2 id="cta-title">Start with a small scan</h2>
              <p>
                Create an account, submit a snippet or a few files, and follow
                the evidence from SAST finding to function risk to report.
              </p>
            </div>
            <div className="cg-cta__actions">
              <Link className="cg-btn cg-btn--primary cg-btn--lg" to="/register">
                Create an account
              </Link>
              <Link
                className="cg-btn cg-btn--lg cg-cta__secondary"
                to="/login"
              >
                Sign in
              </Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
