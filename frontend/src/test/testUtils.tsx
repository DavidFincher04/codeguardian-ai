import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { vi } from "vitest";

import { AppRoutes } from "@/app/router";
import { AuthProvider } from "@/features/auth/AuthProvider";
import type { User } from "@/lib/api/types";

export const testUser: User = {
  id: "00000000-0000-4000-8000-000000000001",
  email: "analyst@example.com",
  display_name: "Analyst",
  created_at: "2026-12-27T10:00:00Z",
};

export function jsonResponse(
  body: unknown,
  init: { status?: number; headers?: Record<string, string> } = {},
): Response {
  return new Response(JSON.stringify(body), {
    status: init.status ?? 200,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers ?? {}),
    },
  });
}

export function emptyResponse(status = 204): Response {
  return new Response(null, { status });
}

export function errorResponse(
  status: number,
  code: string,
  message: string,
  details: Record<string, unknown> | null = null,
): Response {
  return jsonResponse(
    { error: { code, message, details } },
    { status },
  );
}

export type FetchHandler = (
  url: string,
  init: RequestInit,
) => Response | Promise<Response>;

export function mockFetch(handler: FetchHandler) {
  const fn = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    return Promise.resolve(handler(url, init ?? {}));
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}

/** Default handler: `/auth/me` resolves to 401 unless overridden. */
export function anonymousHandler(
  overrides: (url: string, init: RequestInit) => Response | Promise<Response> | undefined = () =>
    undefined,
): FetchHandler {
  return (url, init) => {
    const custom = overrides(url, init);
    if (custom !== undefined) {
      return custom;
    }
    if (url.endsWith("/api/v1/auth/me")) {
      return errorResponse(401, "UNAUTHENTICATED", "Not signed in.");
    }
    return errorResponse(404, "NOT_FOUND", "Not found.");
  };
}

/** Handler where `/auth/me` resolves to `testUser`. */
export function authenticatedHandler(
  overrides: (url: string, init: RequestInit) => Response | Promise<Response> | undefined = () =>
    undefined,
): FetchHandler {
  return (url, init) => {
    const custom = overrides(url, init);
    if (custom !== undefined) {
      return custom;
    }
    if (url.endsWith("/api/v1/auth/me")) {
      return jsonResponse(testUser);
    }
    return errorResponse(404, "NOT_FOUND", "Not found.");
  };
}

function LocationProbe() {
  const location = useLocation();
  return (
    <output data-testid="location">
      {location.pathname}
      {location.search}
      {location.hash}
    </output>
  );
}

export function renderRoutes(initialEntry = "/") {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: 0 },
      mutations: { retry: false },
    },
  });
  const result = render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[initialEntry]}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AuthProvider>
          <AppRoutes />
          <LocationProbe />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return {
    ...result,
    location: () => screen.getByTestId("location").textContent,
  };
}
