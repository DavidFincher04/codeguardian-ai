import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { ModelCard, ModelCardResponse } from "@/lib/api/types";
import {
  anonymousHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

import sampleModelCardJson from "../../../../../fixtures/sample-model-card.json";

import { MethodologyPage } from "../MethodologyPage";

const MODEL_CARD_URL = "/api/v1/meta/model-card";
const sampleModelCard = sampleModelCardJson as unknown as ModelCard;

const CAG_CITATION =
  "Nguyen et al., Code Aggregate Graph: Effective Representation for Graph Neural Networks to Detect Vulnerable Code, IEEE Access 2022, DOI 10.1109/ACCESS.2022.3216395";

function modelCardResponse(
  overrides: Partial<ModelCardResponse> = {},
): ModelCardResponse {
  return {
    available: true,
    model_version: "cag-gnn-v1",
    model_card: sampleModelCard,
    graph_mode: "full",
    rules_summary: { bandit_enabled: true, semgrep_rule_count: 12 },
    ...overrides,
  };
}

function renderPage() {
  return render(
    <MemoryRouter
      initialEntries={["/methodology"]}
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <MethodologyPage />
    </MemoryRouter>,
  );
}

describe("MethodologyPage", () => {
  it("renders the static methodology pipeline, scope statements and CAG citation", async () => {
    mockFetch((url) => {
      if (url === MODEL_CARD_URL) {
        return jsonResponse(
          modelCardResponse({
            available: false,
            model_version: null,
            model_card: null,
            graph_mode: null,
            rules_summary: { bandit_enabled: true, semgrep_rule_count: 4 },
          }),
        );
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    const { container } = renderPage();
    await screen.findByText(
      "Model card not available in this deployment yet",
    );

    // Single h1 containing "Methodology" (frozen smoke test requirement).
    const h1s = screen.getAllByRole("heading", { level: 1 });
    expect(h1s).toHaveLength(1);
    expect(h1s[0]).toHaveTextContent("Methodology");
    expect(
      screen.getByText("How CodeGuardian AI analyzes code"),
    ).toBeInTheDocument();

    // Pipeline stages.
    expect(
      screen.getByRole("heading", { name: "Analysis pipeline" }),
    ).toBeInTheDocument();
    for (const title of [
      "Intake & validation",
      "Static analysis (SAST)",
      "CAG-style graph",
      "GNN risk scoring",
      "Deterministic explanations & reports",
    ]) {
      expect(
        screen.getByRole("heading", { name: title }),
      ).toBeInTheDocument();
    }

    const text = container.textContent ?? "";
    expect(text).toContain("Bandit");
    expect(text).toContain("Semgrep OSS");
    expect(text).toContain("Bandit analyzes Python files");
    expect(text).toContain("Semgrep OSS runs locally");
    expect(text).toContain("attention pooling");
    expect(text).toContain("pure-PyTorch");
    expect(text).toContain("CPU");
    expect(
      screen.getAllByText("C/C++ only").length,
    ).toBeGreaterThanOrEqual(2);
    expect(text).toContain(
      "JavaScript, TypeScript and Python receive SAST findings only.",
    );
    expect(text).toContain(
      "The CAG-style graph and GNN risk scoring path is C/C++ only.",
    );

    // Prototype honesty and scope.
    expect(
      screen.getByRole("heading", { name: "What this is" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "What this is not" }),
    ).toBeInTheDocument();
    expect(text).toContain("security-defect risk");
    expect(text).toContain("not a CWE prediction");
    expect(text).toContain("not proof that a vulnerability is exploitable");
    expect(text).toContain("never executed or compiled");
    expect(text).toContain("no LLM is called");
    expect(text).toContain("Not a code execution or compilation service");
    expect(text).toContain("no LLM-generated explanations");
    expect(text).toContain(
      "Not a CWE-level machine-learning classifier and not an exploit proof",
    );

    // CAG citation.
    expect(screen.getByText(CAG_CITATION)).toBeInTheDocument();

    // Rules summary and links.
    expect(screen.getByText("4 local rules")).toBeInTheDocument();
    expect(screen.getByText("Enabled")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Home" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/login",
    );
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "href",
      "/app",
    );

    // The public layout owns <main>; the feature page must not nest one.
    expect(container.querySelector("main")).toBeNull();
  });

  it("renders every model card field from the API as text", async () => {
    mockFetch((url) => {
      if (url === MODEL_CARD_URL) {
        return jsonResponse(modelCardResponse());
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    const { container } = renderPage();

    expect(
      await screen.findByRole("heading", {
        name: sampleModelCard.title,
      }),
    ).toBeInTheDocument();

    const text = container.textContent ?? "";

    // Identity and intended/out-of-scope use.
    expect(text).toContain("cag-gnn-v1");
    expect(text).toContain(sampleModelCard.summary);
    expect(text).toContain(sampleModelCard.intended_use);
    expect(text).toContain(sampleModelCard.out_of_scope_use);

    // Dataset.
    expect(text).toContain(sampleModelCard.dataset.name);
    expect(text).toContain(sampleModelCard.dataset.source);
    expect(text).toContain(sampleModelCard.dataset.license);
    expect(text).toContain(sampleModelCard.dataset.label_definition);
    expect(text).toContain(sampleModelCard.dataset.caveat);
    expect(screen.getByText("1000")).toBeInTheDocument();
    expect(screen.getByText("560")).toBeInTheDocument();

    // Graph.
    expect(screen.getByText("block-other")).toBeInTheDocument();
    expect(screen.getByText("postdom")).toBeInTheDocument();
    expect(text).toContain(sampleModelCard.graph.caveat);
    expect(text).toContain(sampleModelCard.graph.builder_version);

    // Training summary.
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("0.001")).toBeInTheDocument();
    expect(screen.getByText("12345")).toBeInTheDocument();
    expect(screen.getByText("FIXTURE — CPU")).toBeInTheDocument();
    expect(screen.getByText("0.5")).toBeInTheDocument();

    // Evaluation metrics table.
    expect(screen.getByText("0.1234")).toBeInTheDocument();
    expect(screen.getByText("0.2345")).toBeInTheDocument();
    expect(screen.getAllByText("0.3456").length).toBeGreaterThan(0);
    expect(screen.getByText("0.2842")).toBeInTheDocument();
    expect(screen.getAllByText("0.4567").length).toBeGreaterThan(0);
    expect(screen.getByText("40")).toBeInTheDocument();
    expect(screen.getByText("20")).toBeInTheDocument();
    expect(screen.getAllByText("30").length).toBe(2);

    // Majority baseline and ablation.
    expect(screen.getByText("0.5678")).toBeInTheDocument();
    expect(screen.getByText("0")).toBeInTheDocument();
    expect(screen.getByText("0.1")).toBeInTheDocument();
    expect(screen.getByText("0.2")).toBeInTheDocument();
    expect(screen.getByText("0.3")).toBeInTheDocument();

    // Limitations.
    for (const limitation of sampleModelCard.limitations) {
      expect(screen.getByText(limitation)).toBeInTheDocument();
    }

    // Citation from the card.
    expect(screen.getByText(sampleModelCard.citation.paper)).toBeInTheDocument();
    expect(
      screen.getByText(`DOI: ${sampleModelCard.citation.doi}`),
    ).toBeInTheDocument();

    // Rules summary.
    expect(screen.getByText("Enabled")).toBeInTheDocument();
    expect(screen.getByText("12 local rules")).toBeInTheDocument();

    // Single h1 and no nested <main>.
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
    expect(container.querySelector("main")).toBeNull();
  });

  it('shows "not run" when the AST-only ablation is null', async () => {
    const card: ModelCard = {
      ...sampleModelCard,
      evaluation: {
        ...sampleModelCard.evaluation,
        ablation_ast_only: null,
      },
    };
    mockFetch((url) => {
      if (url === MODEL_CARD_URL) {
        return jsonResponse(modelCardResponse({ model_card: card }));
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    renderPage();

    expect(
      await screen.findByRole("heading", { name: sampleModelCard.title }),
    ).toBeInTheDocument();
    expect(screen.getByText("not run")).toBeInTheDocument();
  });

  it("renders a calm unavailable state with the rules summary when the card is unavailable", async () => {
    mockFetch((url) => {
      if (url === MODEL_CARD_URL) {
        return jsonResponse(
          modelCardResponse({
            available: false,
            model_version: null,
            model_card: null,
            graph_mode: null,
            rules_summary: { bandit_enabled: false, semgrep_rule_count: 3 },
          }),
        );
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    const { container } = renderPage();

    expect(
      await screen.findByText(
        "Model card not available in this deployment yet",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(sampleModelCard.title)).toBeNull();
    expect(screen.getByText("Disabled")).toBeInTheDocument();
    expect(screen.getByText("3 local rules")).toBeInTheDocument();

    // Static content still renders.
    expect(
      screen.getByRole("heading", { name: "Analysis pipeline" }),
    ).toBeInTheDocument();
    expect(container.querySelector("main")).toBeNull();
  });

  it("never leaks request errors when the model card request fails", async () => {
    mockFetch((url) => {
      if (url === MODEL_CARD_URL) {
        return errorResponse(
          500,
          "INTERNAL_ERROR",
          "secret stack trace at /srv/private/path",
        );
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    const { container } = renderPage();

    expect(
      await screen.findByText(
        "Model card not available in this deployment yet",
      ),
    ).toBeInTheDocument();

    const text = container.textContent ?? "";
    expect(text).not.toContain("secret stack trace");
    expect(text).not.toContain("/srv/private/path");
    expect(text).not.toContain("INTERNAL_ERROR");
    expect(
      screen.getByText("Rules summary is not available in this deployment."),
    ).toBeInTheDocument();

    // Static methodology content remains available.
    expect(
      screen.getByRole("heading", { name: "Analysis pipeline" }),
    ).toBeInTheDocument();
    expect(screen.getByText(CAG_CITATION)).toBeInTheDocument();
  });

  it("renders publicly at /methodology without authentication", async () => {
    mockFetch(
      anonymousHandler((url) => {
        if (url === MODEL_CARD_URL) {
          return jsonResponse(modelCardResponse());
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes("/methodology");

    const heading = await screen.findByRole("heading", { level: 1 });
    expect(heading).toHaveTextContent("Methodology");
    expect(
      screen.getByText("How CodeGuardian AI analyzes code"),
    ).toBeInTheDocument();
    expect(location()).toBe("/methodology");

    expect(
      await screen.findByRole("heading", { name: sampleModelCard.title }),
    ).toBeInTheDocument();

    // PublicLayout provides the single <main> landmark.
    expect(document.querySelectorAll("main")).toHaveLength(1);
  });
});
