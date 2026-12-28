import { describe, expect, it } from "vitest";

import { api, ApiError, apiRequest, queryKeys } from "@/lib/api";

import {
  emptyResponse,
  errorResponse,
  jsonResponse,
  mockFetch,
} from "./testUtils";

function headerOf(init: RequestInit, name: string): string | null {
  return new Headers(init.headers).get(name);
}

describe("apiRequest", () => {
  it("calls /api/v1 with cookie credentials and parses JSON", async () => {
    const fetchMock = mockFetch(() =>
      jsonResponse({ id: "u1", email: "a@b.co" }),
    );
    const result = await apiRequest<{ id: string; email: string }>("/auth/me");

    expect(result).toEqual({ id: "u1", email: "a@b.co" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/me");
    expect(init.credentials).toBe("include");
    expect(init.method).toBeUndefined();
    expect(headerOf(init, "accept")).toBe("application/json");
    expect(headerOf(init, "content-type")).toBeNull();
  });

  it("does not double-prefix paths that already start with /api/", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ ok: true }));
    await apiRequest("/api/v1/health");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/health");
  });

  it("sends JSON Content-Type only for string bodies and parses the response", async () => {
    const fetchMock = mockFetch(() =>
      jsonResponse({ id: "u1", email: "a@b.co" }, { status: 201 }),
    );
    const user = await apiRequest("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email: "a@b.co", password: "password123" }),
    });

    expect(user).toEqual({ id: "u1", email: "a@b.co" });
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(headerOf(init, "content-type")).toBe("application/json");
  });

  it("resolves 204 and empty bodies to undefined", async () => {
    mockFetch(() => emptyResponse(204));
    await expect(
      apiRequest("/auth/logout", { method: "POST" }),
    ).resolves.toBeUndefined();

    mockFetch(() => new Response("", { status: 200 }));
    await expect(apiRequest("/empty")).resolves.toBeUndefined();
  });

  it("parses the error envelope into ApiError with status, code, message and details", async () => {
    mockFetch(() =>
      errorResponse(422, "VALIDATION_ERROR", "Invalid input.", {
        field: "email",
      }),
    );

    const error = await apiRequest("/auth/register", {
      method: "POST",
      body: "{}",
    }).catch((caught: unknown) => caught);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toBeInstanceOf(Error);
    const apiError = error as ApiError;
    expect(apiError.status).toBe(422);
    expect(apiError.code).toBe("VALIDATION_ERROR");
    expect(apiError.message).toBe("Invalid input.");
    expect(apiError.details).toEqual({ field: "email" });
  });

  it("normalizes transport failures to NETWORK_ERROR with status 0", async () => {
    mockFetch(() => {
      throw new TypeError("Failed to fetch");
    });

    const error = (await apiRequest("/health").catch(
      (caught: unknown) => caught,
    )) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(0);
    expect(error.code).toBe("NETWORK_ERROR");
    expect(error.details).toBeNull();
    expect(error.message.length).toBeGreaterThan(0);
  });

  it("falls back to a status-based error when the error body is not an envelope", async () => {
    mockFetch(
      () =>
        new Response("<html>gateway error</html>", {
          status: 502,
          headers: { "Content-Type": "text/html" },
        }),
    );

    const error = (await apiRequest("/health").catch(
      (caught: unknown) => caught,
    )) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.status).toBe(502);
    expect(error.code).toBe("INTERNAL_ERROR");
    expect(error.details).toBeNull();
  });

  it("rejects invalid JSON on a JSON success response", async () => {
    mockFetch(
      () =>
        new Response("{not-json", {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
    );

    const error = (await apiRequest("/health").catch(
      (caught: unknown) => caught,
    )) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("INVALID_RESPONSE");
  });

  it("returns raw text for a non-JSON success response", async () => {
    mockFetch(
      () =>
        new Response("hello", {
          status: 200,
          headers: { "Content-Type": "text/plain" },
        }),
    );
    await expect(apiRequest<string>("/text")).resolves.toBe("hello");
  });
});

describe("grouped API client", () => {
  it("sends multipart FormData without a manual Content-Type", async () => {
    const fetchMock = mockFetch(() =>
      jsonResponse(
        {
          id: "s1",
          status: "queued",
          status_url: "/api/v1/scans/s1",
        },
        { status: 202 },
      ),
    );
    const form = new FormData();
    form.set("mode", "paste");
    form.set("filename", "a.py");
    form.set("content", "print('hi')");

    const accepted = await api.scans.create(form);

    expect(accepted.id).toBe("s1");
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/scans");
    expect(init.method).toBe("POST");
    expect(init.body).toBe(form);
    expect(headerOf(init, "content-type")).toBeNull();
    expect(init.credentials).toBe("include");
  });

  it("encodes ids and build filter query strings", async () => {
    const fetchMock = mockFetch(() => jsonResponse({ items: [], total: 0 }));

    await api.scans.get("scan/1");
    await api.scans.list({
      status: "completed",
      language: "python",
      limit: 10,
      offset: 20,
    });
    await api.results.findings("scan/1", {
      severity: "high",
      source: "bandit",
      language: "python",
      cwe: "CWE-95",
      file_id: "f1",
      limit: 5,
      offset: 0,
    });
    await api.results.functions("scan 1");
    await api.results.graph("scan 1", "fn/2");
    await api.scans.delete("scan 1");
    await api.scans.files("scan 1");

    const calls = fetchMock.mock.calls as unknown as Array<[string, RequestInit]>;
    expect(calls.map(([url]) => url)).toEqual([
      "/api/v1/scans/scan%2F1",
      "/api/v1/scans?status=completed&language=python&limit=10&offset=20",
      "/api/v1/scans/scan%2F1/findings?severity=high&source=bandit&language=python&cwe=CWE-95&file_id=f1&limit=5&offset=0",
      "/api/v1/scans/scan%201/functions",
      "/api/v1/scans/scan%201/functions/fn%2F2/graph",
      "/api/v1/scans/scan%201",
      "/api/v1/scans/scan%201/files",
    ]);
    expect(calls[5]?.[1].method).toBe("DELETE");
  });

  it("covers auth, reports, analytics, meta and health endpoints", async () => {
    const fetchMock = mockFetch((url) => {
      if (url.includes("/report?format=json")) {
        return jsonResponse({ report_version: "1.0" });
      }
      if (url.includes("/report?format=html")) {
        return new Response("<html></html>", {
          status: 200,
          headers: { "Content-Type": "text/html" },
        });
      }
      if (url.endsWith("/meta/model-card")) {
        return jsonResponse({ schema_version: "model-card-1" });
      }
      if (url.endsWith("/analytics/summary")) {
        return jsonResponse({ scans_total: 1 });
      }
      if (url.endsWith("/health")) {
        return jsonResponse({ status: "ok" });
      }
      if (url.endsWith("/auth/logout")) {
        return emptyResponse(204);
      }
      return jsonResponse({ id: "u1", email: "a@b.co" });
    });

    await api.auth.register({ email: "a@b.co", password: "password123" });
    await api.auth.login({ email: "a@b.co", password: "password123" });
    await expect(api.auth.logout()).resolves.toBeUndefined();
    await api.auth.me();
    await api.reports.reportJson("s 1");
    await api.analytics.summary();
    await api.meta.modelCard();
    await api.health.get();
    await api.health.health();

    const urls = (fetchMock.mock.calls as unknown as Array<[string]>).map(
      ([url]) => url,
    );
    expect(urls).toEqual([
      "/api/v1/auth/register",
      "/api/v1/auth/login",
      "/api/v1/auth/logout",
      "/api/v1/auth/me",
      "/api/v1/scans/s%201/report?format=json",
      "/api/v1/analytics/summary",
      "/api/v1/meta/model-card",
      "/api/v1/health",
      "/api/v1/health",
    ]);
    expect(api.reports.reportHtmlUrl("s 1")).toBe(
      "/api/v1/scans/s%201/report?format=html",
    );
  });

  it("exposes stable query-key factories", () => {
    expect(queryKeys.auth.me()).toEqual(["auth", "me"]);
    expect(queryKeys.scans.all()).toEqual(["scans"]);
    expect(queryKeys.scans.list({ limit: 5 })).toEqual([
      "scans",
      "list",
      { limit: 5 },
    ]);
    expect(queryKeys.scan.detail("s1")).toEqual(["scans", "s1"]);
    expect(queryKeys.files.list("s1")).toEqual(["scans", "s1", "files"]);
    expect(queryKeys.findings.all("s1")).toEqual(["scans", "s1", "findings"]);
    expect(queryKeys.findings.list("s1", { severity: "high" })).toEqual([
      "scans",
      "s1",
      "findings",
      { severity: "high" },
    ]);
    expect(queryKeys.functions.list("s1")).toEqual([
      "scans",
      "s1",
      "functions",
    ]);
    expect(queryKeys.graph.detail("s1", "f1")).toEqual([
      "scans",
      "s1",
      "functions",
      "f1",
      "graph",
    ]);
    expect(queryKeys.report.json("s1")).toEqual(["scans", "s1", "report"]);
    expect(queryKeys.analytics.summary()).toEqual(["analytics", "summary"]);
    expect(queryKeys.meta.modelCard()).toEqual(["meta", "model-card"]);
  });
});
