import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";

import { describeScanError } from "../scanErrors";

const CASES: Array<[string, RegExp, string?]> = [
  ["PAYLOAD_TOO_LARGE", /1 MB total size limit/],
  ["TOO_MANY_FILES", /at most 20 files/],
  ["UNSUPPORTED_FILE", /Allowed extensions/, "bad.exe"],
  ["NO_SUPPORTED_FILES", /None of the submitted files/],
  ["BINARY_FILE", /readable source text/],
  ["DUPLICATE_FILENAME", /same name/],
  ["EMPTY_SCAN", /Add some source code/],
  ["ZIP_UNSUPPORTED", /ZIP archive/],
  ["ZIP_UNSAFE", /ZIP archive/],
  ["RATE_LIMITED", /Wait a moment/],
  ["NETWORK_ERROR", /Unable to reach the server/],
];

describe("describeScanError", () => {
  it.each(CASES)("maps %s to friendly copy", (code, pattern, detail) => {
    const error = new ApiError(400, {
      code,
      message: detail ?? "Server message",
      details: null,
    });
    const described = describeScanError(error);
    expect(described.title).not.toBe("");
    expect(described.message).toMatch(pattern);
    if (detail) {
      expect(described.detail).toBe(detail);
    }
  });

  it("uses server detail as the primary message for VALIDATION_ERROR", () => {
    const error = new ApiError(422, {
      code: "VALIDATION_ERROR",
      message: "filename: must not be empty",
      details: null,
    });
    const described = describeScanError(error);
    expect(described.title).toBe("Check the scan details");
    expect(described.message).toBe("filename: must not be empty");
    expect(described.detail).toBeNull();
  });

  it("drops overly long server details and never leaks them for network errors", () => {
    const long = new ApiError(413, {
      code: "PAYLOAD_TOO_LARGE",
      message: "x".repeat(400),
      details: null,
    });
    expect(describeScanError(long).detail).toBeNull();

    const network = new ApiError(0, {
      code: "NETWORK_ERROR",
      message: "Unable to reach the server. Check your connection and try again.",
      details: null,
    });
    const described = describeScanError(network);
    expect(described.title).toBe("Connection problem");
    expect(described.detail).toBeNull();
  });

  it("falls back for unknown errors", () => {
    expect(describeScanError(new Error("boom")).message).toBe("boom");
    expect(describeScanError("nope").title).toBe("Scan could not be started");
  });
});
