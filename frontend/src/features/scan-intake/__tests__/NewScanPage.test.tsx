import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeAll, describe, expect, it, vi } from "vitest";

import {
  authenticatedHandler,
  errorResponse,
  jsonResponse,
  mockFetch,
  renderRoutes,
} from "@/test/testUtils";

const ACCEPTED_ID = "33333333-3333-4333-8333-333333333333";

beforeAll(() => {
  if (typeof Range !== "undefined") {
    Range.prototype.getClientRects = () => [] as unknown as DOMRectList;
    Range.prototype.getBoundingClientRect = () =>
      ({
        x: 0,
        y: 0,
        top: 0,
        left: 0,
        bottom: 0,
        right: 0,
        width: 0,
        height: 0,
        toJSON: () => ({}),
      }) as DOMRect;
  }
});

function makeFile(name: string, content = "print('hi')\n"): File {
  return new File([content], name, { type: "text/plain" });
}

describe("NewScanPage", () => {
  it("shows the analysis note, defaults to snippet.py and validates paste input", async () => {
    const user = userEvent.setup();
    mockFetch(authenticatedHandler());

    renderRoutes("/app/scan/new");

    expect(
      await screen.findByRole("heading", { level: 1, name: "New scan" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Submitted code is analyzed as text only; it is never executed or compiled\./),
    ).toBeInTheDocument();
    expect(screen.getByText(/Supported languages: Python, JavaScript, TypeScript, C and C\+\+/)).toBeInTheDocument();

    const filename = screen.getByLabelText("Filename");
    expect(filename).toHaveValue("snippet.py");
    expect(screen.getByText(/Detected language: Python\./)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Start scan" }));
    expect(
      await screen.findByText("Paste some source code before starting the scan."),
    ).toBeInTheDocument();

    await user.clear(filename);
    await user.type(filename, "..evil.py");
    expect(
      await screen.findByText(/cannot contain '\.\.'/),
    ).toBeInTheDocument();

    const fetchMock = vi.mocked(fetch);
    expect(
      fetchMock.mock.calls.some(
        ([input, init]) =>
          String(input).includes("/api/v1/scans") && init?.method === "POST",
      ),
    ).toBe(false);
  });

  it("submits pasted code as multipart FormData and navigates to the new scan", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(
      authenticatedHandler((url, init) => {
        if (url === "/api/v1/scans" && init.method === "POST") {
          return jsonResponse(
            {
              id: ACCEPTED_ID,
              status: "queued",
              created_at: "2026-12-27T10:00:00Z",
            },
            { status: 202 },
          );
        }
        if (url === `/api/v1/scans/${ACCEPTED_ID}`) {
          return errorResponse(404, "NOT_FOUND", "Not found.");
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes("/app/scan/new");
    await screen.findByRole("heading", { level: 1, name: "New scan" });

    const editor = await screen.findByLabelText("Source code");
    await user.click(editor);
    await user.paste("print('hello')\n");

    await user.click(screen.getByRole("button", { name: "Start scan" }));

    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${ACCEPTED_ID}`);
    });

    const postCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input) === "/api/v1/scans" && init?.method === "POST",
    );
    expect(postCall).toBeTruthy();
    const [, init] = postCall!;
    expect(init?.body).toBeInstanceOf(FormData);
    const formData = init?.body as FormData;
    expect(formData.get("mode")).toBe("paste");
    expect(formData.get("filename")).toBe("snippet.py");
    expect(formData.get("content")).toBe("print('hello')\n");
    const headers = new Headers(init?.headers);
    expect(headers.has("Content-Type")).toBe(false);
  });

  it("validates uploaded files, supports removal and submits repeated files entries", async () => {
    const user = userEvent.setup();
    const fetchMock = mockFetch(
      authenticatedHandler((url, init) => {
        if (url === "/api/v1/scans" && init.method === "POST") {
          return jsonResponse(
            {
              id: ACCEPTED_ID,
              status: "queued",
              created_at: "2026-12-27T10:00:00Z",
            },
            { status: 202 },
          );
        }
        if (url === `/api/v1/scans/${ACCEPTED_ID}`) {
          return errorResponse(404, "NOT_FOUND", "Not found.");
        }
        return undefined;
      }),
    );

    const { location } = renderRoutes("/app/scan/new");
    await screen.findByRole("heading", { level: 1, name: "New scan" });
    await user.click(screen.getByRole("tab", { name: "Upload files" }));

    expect(
      screen.getByText("Drag and drop source files here"),
    ).toBeInTheDocument();

    const input = document.querySelector<HTMLInputElement>(
      'input[name="files"]',
    );
    expect(input).not.toBeNull();

    fireEvent.change(input!, {
      target: {
        files: [makeFile("app.py"), makeFile("tool.exe"), makeFile("app.py")],
      },
    });

    expect(
      await screen.findByText("Some files were not added"),
    ).toBeInTheDocument();
    expect(screen.getByText(/Unsupported file type/)).toBeInTheDocument();
    expect(screen.getByText(/already selected/)).toBeInTheDocument();

    const list = screen.getByRole("list", { name: "Selected files" });
    expect(list).toHaveTextContent("app.py");
    expect(list).not.toHaveTextContent("tool.exe");

    await user.click(screen.getByRole("button", { name: "Remove app.py" }));
    expect(screen.queryByRole("list", { name: "Selected files" })).toBeNull();

    fireEvent.change(input!, {
      target: { files: [makeFile("a.py"), makeFile("b.js")] },
    });
    await user.click(screen.getByRole("button", { name: "Start scan" }));

    await waitFor(() => {
      expect(location()).toBe(`/app/scans/${ACCEPTED_ID}`);
    });

    const postCall = fetchMock.mock.calls.find(
      ([input, init]) =>
        String(input) === "/api/v1/scans" && init?.method === "POST",
    );
    const formData = postCall?.[1]?.body as FormData;
    expect(formData.get("mode")).toBe("files");
    const sentFiles = formData.getAll("files") as File[];
    expect(sentFiles.map((file) => file.name)).toEqual(["a.py", "b.js"]);
  });

  it("maps scan-creation API errors to an accessible focused alert with secondary detail", async () => {
    const user = userEvent.setup();
    mockFetch(
      authenticatedHandler((url, init) => {
        if (url === "/api/v1/scans" && init.method === "POST") {
          return errorResponse(
            413,
            "PAYLOAD_TOO_LARGE",
            "multipart body exceeds 1048576 bytes",
          );
        }
        return undefined;
      }),
    );

    renderRoutes("/app/scan/new");
    await screen.findByRole("heading", { level: 1, name: "New scan" });
    await user.click(screen.getByRole("tab", { name: "Upload files" }));

    const input = document.querySelector<HTMLInputElement>(
      'input[name="files"]',
    );
    fireEvent.change(input!, { target: { files: [makeFile("app.py")] } });
    await user.click(screen.getByRole("button", { name: "Start scan" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Submission is too large");
    expect(alert).toHaveTextContent(/exceeds the 1 MB total size limit/);
    expect(alert).toHaveTextContent(
      "Server detail: multipart body exceeds 1048576 bytes",
    );
    await waitFor(() => {
      expect(alert).toHaveFocus();
    });
  });

  it("shows an empty-selection error on the files tab", async () => {
    const user = userEvent.setup();
    mockFetch(authenticatedHandler());
    renderRoutes("/app/scan/new");
    await screen.findByRole("heading", { level: 1, name: "New scan" });
    await user.click(screen.getByRole("tab", { name: "Upload files" }));
    await user.click(screen.getByRole("button", { name: "Start scan" }));

    expect(
      await screen.findByText(
        "Add at least one source file before starting the scan.",
      ),
    ).toBeInTheDocument();
  });
});
