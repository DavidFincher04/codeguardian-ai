import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "../App";

describe("placeholder app", () => {
  it("mounts the landing route at /", () => {
    window.history.pushState({}, "", "/");
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "CodeGuardian AI",
    );
  });

  it("mounts the methodology route", () => {
    window.history.pushState({}, "", "/methodology");
    render(<App />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Methodology",
    );
  });
});
