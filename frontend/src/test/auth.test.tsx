import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AuthProvider, useAuth } from "@/features/auth/AuthProvider";

import {
  anonymousHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  testUser,
} from "./testUtils";

function AuthProbe() {
  const { user, isLoading, login, register, logout } = useAuth();
  return (
    <div>
      <p data-testid="state">
        {isLoading ? "loading" : user ? `user:${user.email}` : "anonymous"}
      </p>
      <button
        type="button"
        onClick={() => {
          login({ email: "a@b.co", password: "password123" }).catch(
            () => undefined,
          );
        }}
      >
        login
      </button>
      <button
        type="button"
        onClick={() => {
          register({ email: "new@b.co", password: "password123" }).catch(
            () => undefined,
          );
        }}
      >
        register
      </button>
      <button
        type="button"
        onClick={() => {
          logout().catch(() => undefined);
        }}
      >
        logout
      </button>
    </div>
  );
}

function renderProvider() {
  return render(
    <AuthProvider>
      <AuthProbe />
    </AuthProvider>,
  );
}

describe("AuthProvider", () => {
  it("shows loading while /auth/me is pending, then authenticates", async () => {
    let resolveMe: ((response: Response) => void) | undefined;
    mockFetch(
      () =>
        new Promise<Response>((resolve) => {
          resolveMe = resolve;
        }),
    );

    renderProvider();
    expect(screen.getByTestId("state")).toHaveTextContent("loading");

    await act(async () => {
      resolveMe?.(jsonResponse(testUser));
    });

    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent(
        `user:${testUser.email}`,
      ),
    );
  });

  it("treats a 401 from /auth/me as anonymous", async () => {
    const fetchMock = mockFetch(anonymousHandler());
    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent("anonymous"),
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/auth/me");
  });

  it("treats a network failure from /auth/me as anonymous without throwing", async () => {
    mockFetch(() => {
      throw new TypeError("Failed to fetch");
    });
    renderProvider();

    expect(
      await screen.findByText("anonymous", undefined, { timeout: 2000 }),
    ).toBeInTheDocument();
  });

  it("sets the user from login, register and clears on logout", async () => {
    const registeredUser = {
      ...testUser,
      id: "00000000-0000-4000-8000-000000000002",
      email: "new@b.co",
    };
    const fetchMock = mockFetch((url, init) => {
      if (url.endsWith("/auth/me")) {
        return errorResponse(401, "UNAUTHENTICATED", "Not signed in.");
      }
      if (url.endsWith("/auth/login") && init.method === "POST") {
        return jsonResponse(testUser);
      }
      if (url.endsWith("/auth/register") && init.method === "POST") {
        return jsonResponse(registeredUser, { status: 201 });
      }
      if (url.endsWith("/auth/logout") && init.method === "POST") {
        return new Response(null, { status: 204 });
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });
    const user = userEvent.setup();
    renderProvider();

    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent("anonymous"),
    );

    await user.click(screen.getByRole("button", { name: "login" }));
    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent(
        `user:${testUser.email}`,
      ),
    );

    await user.click(screen.getByRole("button", { name: "logout" }));
    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent("anonymous"),
    );

    await user.click(screen.getByRole("button", { name: "register" }));
    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent("user:new@b.co"),
    );

    const logoutCall = fetchMock.mock.calls.find(
      ([url]) => url === "/api/v1/auth/logout",
    );
    expect(logoutCall).toBeDefined();
  });

  it("keeps the signed-in user when logout fails", async () => {
    mockFetch((url) => {
      if (url.endsWith("/auth/me")) {
        return jsonResponse(testUser);
      }
      if (url.endsWith("/auth/logout")) {
        return errorResponse(500, "INTERNAL_ERROR", "Boom.");
      }
      return errorResponse(404, "NOT_FOUND", "Not found.");
    });
    const user = userEvent.setup();
    renderProvider();

    await screen.findByText(`user:${testUser.email}`);
    await user.click(screen.getByRole("button", { name: "logout" }));
    // The unhandled rejection is avoided in AuthProbe via `void`; the user
    // stays signed in because the session cookie was not cleared.
    await waitFor(() =>
      expect(screen.getByTestId("state")).toHaveTextContent(
        `user:${testUser.email}`,
      ),
    );
  });
});
