import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import { LandingPage } from "../LandingPage";

function renderPage() {
  return render(
    <MemoryRouter
      initialEntries={["/"]}
      future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
    >
      <LandingPage />
    </MemoryRouter>,
  );
}

describe("LandingPage", () => {
  it("labels the preview as a demo signal with the real held-out metrics", () => {
    renderPage();

    const text = document.body.textContent ?? "";
    expect(text).toContain("High (demo)");
    expect(text).not.toContain("High risk");
    expect(text).toContain("Demo signal");
    expect(text).toContain("ROC-AUC 0.53");
    expect(text).toContain("0.49–0.57");
    expect(text).toContain("accuracy 0.51");
    expect(text).toContain("F1 0.50");
    expect(text).toContain("majority-class baseline (accuracy 0.56)");
    expect(text).toContain("insufficient evidence");
  });

  it("shows skipped fixture functions as not scored and keeps their reason", () => {
    renderPage();

    const scoredBadges = screen.getAllByText("Not scored");
    expect(scoredBadges.length).toBeGreaterThan(0);
    expect(
      screen.getByText(/Function skipped: unsupported construct goto/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/A skipped function is shown with its reason/),
    ).toBeInTheDocument();
  });
});
