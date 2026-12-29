import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("cytoscape", async () => {
  const mod = await import("./cytoscapeMock");
  return { default: mod.cytoscapeMock };
});

import {
  authenticatedHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

import { GraphExplorerPage } from "../GraphExplorerPage";
import { resetCytoscapeMock } from "./cytoscapeMock";
import {
  FUNCTION_IDS,
  SCAN_ID,
  functionList,
  functionsPath,
  graphApiOverride,
  graphPath,
  sampleFunctions,
  type GraphApiOptions,
} from "./graphTestUtils";

const GRAPH_ROUTE = `/app/scans/${SCAN_ID}/graph`;

function setupPageFetch(options: GraphApiOptions = {}) {
  const requests: string[] = [];
  const override = graphApiOverride(options);
  mockFetch(
    authenticatedHandler((url, init) => {
      requests.push(url);
      return override(url, init);
    }),
  );
  return requests;
}

function graphRequests(requests: readonly string[]): string[] {
  return requests.filter((url) => url.endsWith("/graph"));
}

beforeEach(() => {
  resetCytoscapeMock();
});

describe("GraphExplorerPage", () => {
  it("is a named export and renders the h1 immediately without its own <main>", async () => {
    expect(typeof GraphExplorerPage).toBe("function");
    let resolveFunctions!: (response: Response) => void;
    const pendingFunctions = new Promise<Response>((resolve) => {
      resolveFunctions = resolve;
    });
    setupPageFetch({ functionsResponse: () => pendingFunctions });
    renderRoutes(GRAPH_ROUTE);

    // The header renders as soon as the page mounts, while the function list
    // request is still pending.
    const heading = await screen.findByRole("heading", {
      level: 1,
      name: "Graph Explorer",
    });
    expect(heading).toBeInTheDocument();
    expect(screen.getByText("Loading functions\u2026")).toBeInTheDocument();

    // The app shell owns the single <main>; the page must not add another.
    const mains = document.querySelectorAll("main");
    expect(mains).toHaveLength(1);
    expect(mains[0]).toHaveAttribute("id", "main");

    const backLink = screen.getByRole("link", {
      name: "\u2190 Back to scan workspace",
    });
    expect(backLink).toHaveAttribute("href", `/app/scans/${SCAN_ID}`);

    resolveFunctions(jsonResponse(functionList(sampleFunctions.items)));
    await screen.findByText(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(
      screen.getByRole("heading", { level: 1, name: "Graph Explorer" }),
    ).toBeInTheDocument();
  });

  it("reads ?function= from the URL and fetches only that function's graph", async () => {
    const graphRequested: string[] = [];
    const requests = setupPageFetch({
      onGraphRequest: (functionId) => graphRequested.push(functionId),
    });
    renderRoutes(`${GRAPH_ROUTE}?function=${FUNCTION_IDS.classifyBuffer}`);

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Graph Explorer",
      }),
    ).toBeInTheDocument();

    const select = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    await waitFor(() => expect(select.value).toBe(FUNCTION_IDS.classifyBuffer));
    await screen.findByText(/^Graph canvas: 13 nodes and 24 visible edges\./);

    expect(graphRequested).toEqual([FUNCTION_IDS.classifyBuffer]);
    expect(graphRequests(requests)).toEqual([
      graphPath(FUNCTION_IDS.classifyBuffer),
    ]);
    // The query string is preserved for shareable/reload-safe links.
    expect(screen.getByTestId("location")).toHaveTextContent(
      `${GRAPH_ROUTE}?function=${FUNCTION_IDS.classifyBuffer}`,
    );
  });

  it("survives a reload with the same ?function= selection", async () => {
    const entry = `${GRAPH_ROUTE}?function=${FUNCTION_IDS.classifyBuffer}`;
    const first = setupPageFetch();
    const { unmount } = renderRoutes(entry);
    const firstSelect = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    await waitFor(() =>
      expect(firstSelect.value).toBe(FUNCTION_IDS.classifyBuffer),
    );
    await screen.findByText(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(graphRequests(first)).toEqual([
      graphPath(FUNCTION_IDS.classifyBuffer),
    ]);
    unmount();

    resetCytoscapeMock();
    const second = setupPageFetch();
    renderRoutes(entry);
    const secondSelect = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    await waitFor(() =>
      expect(secondSelect.value).toBe(FUNCTION_IDS.classifyBuffer),
    );
    await screen.findByText(/^Graph canvas: 13 nodes and 24 visible edges\./);
    expect(graphRequests(second)).toEqual([
      graphPath(FUNCTION_IDS.classifyBuffer),
    ]);
  });

  it("updates ?function= when the picker changes and refetches the graph", async () => {
    const user = userEvent.setup();
    const requests = setupPageFetch();
    renderRoutes(`${GRAPH_ROUTE}?function=${FUNCTION_IDS.classifyBuffer}`);

    const select = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    await waitFor(() => expect(select.value).toBe(FUNCTION_IDS.classifyBuffer));
    await screen.findByText(/^Graph canvas: 13 nodes and 24 visible edges\./);

    await user.selectOptions(select, FUNCTION_IDS.copyName);

    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        `${GRAPH_ROUTE}?function=${FUNCTION_IDS.copyName}`,
      ),
    );
    expect(select.value).toBe(FUNCTION_IDS.copyName);
    await waitFor(() =>
      expect(graphRequests(requests)).toEqual([
        graphPath(FUNCTION_IDS.classifyBuffer),
        graphPath(FUNCTION_IDS.copyName),
      ]),
    );
    await screen.findByText(/^Graph canvas: 13 nodes and 24 visible edges\./);
  });

  it("handles an unknown ?function= id gracefully with a link back to /app", async () => {
    const requests = setupPageFetch();
    renderRoutes(`${GRAPH_ROUTE}?function=no-such-function`);

    expect(
      await screen.findByRole("heading", { level: 2, name: "Graph not found" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 1, name: "Graph Explorer" }),
    ).toBeInTheDocument();
    const select = (await screen.findByRole("combobox", {
      name: "Function",
    })) as HTMLSelectElement;
    expect(select.value).toBe("no-such-function");
    expect(select).toHaveTextContent("Unknown function (no-such-function)");
    expect(
      screen.getByRole("link", { name: "Back to dashboard" }),
    ).toHaveAttribute("href", "/app");
    expect(graphRequests(requests)).toEqual([graphPath("no-such-function")]);
  });

  it("shows a graceful scan-not-found state with a link back to /app", async () => {
    const requests: string[] = [];
    mockFetch(
      authenticatedHandler((url, init) => {
        requests.push(url);
        const override = graphApiOverride({
          functionsResponse: () =>
            errorResponse(404, "NOT_FOUND", "Scan not found."),
        });
        return override(url, init);
      }),
    );
    renderRoutes(GRAPH_ROUTE);

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Graph Explorer",
      }),
    ).toBeInTheDocument();
    expect(
      await screen.findByRole("heading", { level: 2, name: "Scan not found" }),
    ).toBeInTheDocument();
    const notFound = screen.getByRole("heading", {
      level: 2,
      name: "Scan not found",
    });
    const region = notFound.closest("div");
    expect(
      region
        ? within(region).getByRole("link", { name: "Back to dashboard" })
        : screen.getByRole("link", { name: "Back to dashboard" }),
    ).toHaveAttribute("href", "/app");
    expect(document.querySelectorAll("main")).toHaveLength(1);
    expect(requests).toContain(functionsPath);
    expect(graphRequests(requests)).toEqual([]);
    expect(
      screen.queryByRole("combobox", { name: "Function" }),
    ).not.toBeInTheDocument();
  });
});
