import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "../App";

import { anonymousHandler, mockFetch } from "./testUtils";

describe("app shell smoke", () => {
  it("mounts the landing route at /", async () => {
    mockFetch(anonymousHandler());
    window.history.pushState({}, "", "/");
    render(<App />);
    expect(
      await screen.findByRole("heading", { level: 1 }),
    ).toHaveTextContent("CodeGuardian AI");
  });

  it("mounts the methodology route", async () => {
    mockFetch(anonymousHandler());
    window.history.pushState({}, "", "/methodology");
    render(<App />);
    expect(
      await screen.findByRole("heading", { level: 1 }),
    ).toHaveTextContent("Methodology");
  });

  it("renders the not-found page for unknown routes", async () => {
    mockFetch(anonymousHandler());
    window.history.pushState({}, "", "/does-not-exist");
    render(<App />);
    expect(
      await screen.findByRole("heading", { level: 1, name: "Page not found" }),
    ).toBeInTheDocument();
  });
});
