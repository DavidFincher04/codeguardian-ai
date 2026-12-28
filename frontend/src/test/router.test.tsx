import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import {
  anonymousHandler,
  authenticatedHandler,
  mockFetch,
  renderRoutes,
  testUser,
} from "./testUtils";

describe("public routes", () => {
  it("renders the landing page with shared public header/footer and main landmark", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/");

    expect(
      await screen.findByRole("heading", { level: 1 }),
    ).toHaveTextContent("CodeGuardian AI");
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#main",
    );
    expect(document.querySelector("main#main")).not.toBeNull();

    const primaryNav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(primaryNav).getByRole("link", { name: "Methodology" })).toHaveAttribute(
      "href",
      "/methodology",
    );
    expect(within(primaryNav).getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/login",
    );
    expect(
      within(primaryNav).getByRole("link", { name: "Create account" }),
    ).toHaveAttribute("href", "/register");

    const main = document.querySelector("main#main") as HTMLElement;
    const mainLinks = within(main).getAllByRole("link");
    expect(
      mainLinks.some((link) => link.getAttribute("href") === "/register"),
    ).toBe(true);
    expect(
      mainLinks.some((link) => link.getAttribute("href") === "/login"),
    ).toBe(true);
    expect(
      mainLinks.some((link) => link.getAttribute("href") === "/methodology"),
    ).toBe(true);
  });

  it("renders /methodology inside the public layout", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/methodology");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Methodology" }),
    ).toBeInTheDocument();
    expect(document.querySelector("main#main")).not.toBeNull();
  });

  it("renders the login page for anonymous visitors", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/login");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sign in" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
  });

  it("renders the register page for anonymous visitors", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/register");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Create account" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText(/Display name/)).toBeInTheDocument();
    expect(screen.getByLabelText("Confirm password")).toBeInTheDocument();
  });

  it("renders NotFound for unknown routes", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/no-such-page");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Page not found" }),
    ).toBeInTheDocument();
    const main = document.querySelector("main#main") as HTMLElement;
    expect(within(main).getByText("/no-such-page")).toBeInTheDocument();
  });
});

describe("protected routes", () => {
  it("redirects anonymous visitors from /app to /login with next", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/app");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sign in" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/login?next=%2Fapp",
      ),
    );
  });

  it("redirects anonymous visitors from nested routes preserving path and query", async () => {
    mockFetch(anonymousHandler());
    renderRoutes("/app/scans/abc/graph?function=f1");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Sign in" }),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/login?next=%2Fapp%2Fscans%2Fabc%2Fgraph%3Ffunction%3Df1",
      ),
    );
  });

  it.each([
    {
      path: "/app",
      heading: "Dashboard",
    },
    {
      path: "/app/scan/new",
      heading: "New scan",
    },
    {
      path: "/app/scans/123",
      heading: "Scan workspace",
    },
    {
      path: "/app/scans/123/graph",
      heading: "Graph Explorer",
    },
  ])(
    "renders $path for an authenticated user inside the app shell",
    async ({ path, heading }) => {
      mockFetch(authenticatedHandler());
      renderRoutes(path);

      expect(
        await screen.findByRole("heading", { level: 1, name: heading }),
      ).toBeInTheDocument();
      expect(document.querySelector("main#main")).not.toBeNull();
      expect(screen.getByText(testUser.email)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
        "href",
        "#main",
      );

      const appNav = screen.getByRole("navigation", { name: "App" });
      expect(within(appNav).getByRole("link", { name: "Dashboard" })).toHaveAttribute(
        "href",
        "/app",
      );
      expect(within(appNav).getByRole("link", { name: "Methodology" })).toHaveAttribute(
        "href",
        "/methodology",
      );
      expect(within(appNav).getByRole("link", { name: "New scan" })).toHaveAttribute(
        "href",
        "/app/scan/new",
      );
      expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
    },
  );

  it("indicates the active route in the app shell", async () => {
    mockFetch(authenticatedHandler());
    const view = renderRoutes("/app");
    await screen.findByRole("heading", { level: 1, name: "Dashboard" });
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "New scan" })).not.toHaveAttribute(
      "aria-current",
    );
    view.unmount();

    mockFetch(authenticatedHandler());
    renderRoutes("/app/scan/new");
    await screen.findByRole("heading", { level: 1, name: "New scan" });
    expect(screen.getByRole("link", { name: "New scan" })).toHaveAttribute(
      "aria-current",
      "page",
    );
    expect(screen.getByRole("link", { name: "Dashboard" })).not.toHaveAttribute(
      "aria-current",
    );
  });

  it("redirects authenticated users from /login and /register to /app", async () => {
    mockFetch(authenticatedHandler());
    const loginView = renderRoutes("/login");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(loginView.location()).toBe("/app");
    loginView.unmount();

    mockFetch(authenticatedHandler());
    const registerView = renderRoutes("/register");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Dashboard" }),
    ).toBeInTheDocument();
    expect(registerView.location()).toBe("/app");
  });
});
