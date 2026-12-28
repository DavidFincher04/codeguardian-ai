import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import {
  buildLoginUrl,
  getNextFromSearch,
  getSafeNextPath,
} from "@/lib/navigation";

import {
  anonymousHandler,
  authenticatedHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
  testUser,
} from "./testUtils";

describe("ProtectedRoute", () => {
  it("shows a centered spinner while the session check is pending", async () => {
    let resolveMe: ((response: Response) => void) | undefined;
    mockFetch(
      () =>
        new Promise<Response>((resolve) => {
          resolveMe = resolve;
        }),
    );

    renderRoutes("/app");
    const status = screen.getByRole("status", { name: "Checking your session" });
    expect(status.closest(".cg-route-loading")).not.toBeNull();

    await act(async () => {
      resolveMe?.(errorResponse(401, "UNAUTHENTICATED", "Not signed in."));
    });
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/login?next=%2Fapp",
      ),
    );
  });

  it("redirects anonymous visitors to /login preserving path and search", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/app/scans/abc?tab=findings");

    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/login?next=%2Fapp%2Fscans%2Fabc%3Ftab%3Dfindings",
      ),
    );
    expect(screen.getByRole("heading", { level: 1, name: "Sign in" })).toBeInTheDocument();
  });

  it("returns to the intended protected page after signing in", async () => {
    let signedIn = false;
    mockFetch((url, init) => {
      if (url.endsWith("/auth/me")) {
        return signedIn
          ? jsonResponse(testUser)
          : errorResponse(401, "UNAUTHENTICATED", "Not signed in.");
      }
      if (url.endsWith("/auth/login") && init.method === "POST") {
        signedIn = true;
        return jsonResponse(testUser);
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    const user = userEvent.setup();
    renderRoutes("/app/scans/abc?tab=findings");

    await screen.findByRole("heading", { level: 1, name: "Sign in" });
    await user.type(screen.getByLabelText("Email"), "analyst@example.com");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Scan workspace" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/app/scans/abc?tab=findings",
      ),
    );
    expect(screen.getByText(testUser.email)).toBeInTheDocument();
  });

  it("renders protected pages for an authenticated user", async () => {
    mockFetch(authenticatedHandler());
    renderRoutes("/app");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
  });

  it("redirects authenticated users away from /login to a safe next or /app", async () => {
    mockFetch(authenticatedHandler());
    const first = renderRoutes("/login?next=%2Fapp%2Fscan%2Fnew");
    expect(
      await screen.findByRole("heading", { level: 1, name: "New scan" }),
    ).toBeInTheDocument();
    expect(first.location()).toBe("/app/scan/new");
    first.unmount();

    mockFetch(authenticatedHandler());
    const second = renderRoutes("/login?next=https%3A%2F%2Fevil.example%2F");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(second.location()).toBe("/app");
    second.unmount();

    mockFetch(authenticatedHandler());
    const third = renderRoutes("/register");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(third.location()).toBe("/app");
  });

  it("signs out from the app shell and returns to /login", async () => {
    let signedIn = true;
    mockFetch((url, init) => {
      if (url.endsWith("/auth/me")) {
        return signedIn
          ? jsonResponse(testUser)
          : errorResponse(401, "UNAUTHENTICATED", "Not signed in.");
      }
      if (url.endsWith("/auth/logout") && init.method === "POST") {
        signedIn = false;
        return new Response(null, { status: 204 });
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });

    const user = userEvent.setup();
    renderRoutes("/app");
    await screen.findByRole("heading", { level: 1, name: "Dashboard" });

    const skipLink = screen.getByRole("link", { name: "Skip to main content" });
    expect(skipLink).toHaveAttribute("href", "#main");
    expect(document.querySelector("main#main")).not.toBeNull();
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "aria-current",
      "page",
    );

    await user.click(screen.getByRole("button", { name: "Sign out" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sign in" }),
    ).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("/login");
  });
});

describe("safe next path helpers", () => {
  it("accepts internal paths and rejects external or looping targets", () => {
    expect(getSafeNextPath("/app/scans/1?tab=graph")).toBe(
      "/app/scans/1?tab=graph",
    );
    expect(getSafeNextPath("/login")).toBe("/app");
    expect(getSafeNextPath("/register?next=/app")).toBe("/app");
    expect(getSafeNextPath("https://evil.example/app")).toBe("/app");
    expect(getSafeNextPath("//evil.example/app")).toBe("/app");
    expect(getSafeNextPath("/\\evil.example")).toBe("/app");
    expect(getSafeNextPath("javascript:alert(1)")).toBe("/app");
    expect(getSafeNextPath("/app\n")).toBe("/app");
    expect(getSafeNextPath(null)).toBe("/app");
    expect(getSafeNextPath(undefined, "/fallback")).toBe("/fallback");
  });

  it("extracts next from a search string and builds login URLs", () => {
    expect(getNextFromSearch("?next=%2Fapp%2Fscan%2Fnew")).toBe(
      "/app/scan/new",
    );
    expect(getNextFromSearch("?next=https%3A%2F%2Fevil.example")).toBe("/app");
    expect(buildLoginUrl("/app/scans/1", "?tab=findings")).toBe(
      "/login?next=%2Fapp%2Fscans%2F1%3Ftab%3Dfindings",
    );
  });
});
