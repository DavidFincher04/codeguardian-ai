/** Maps scan-creation API failures to friendly, accessible copy (owner W9). */

import { ApiError } from "@/lib/api";

import { SUPPORTED_EXTENSIONS_LABEL } from "./languages";

export interface ScanErrorDescription {
  title: string;
  /** Friendly primary message shown to the user. */
  message: string;
  /** Secondary server detail (trimmed), when it adds information. */
  detail: string | null;
}

const MAX_DETAIL_LENGTH = 300;

function serverDetail(error: ApiError): string | null {
  const trimmed = error.message.trim();
  if (!trimmed || trimmed.length > MAX_DETAIL_LENGTH) {
    return null;
  }
  return trimmed;
}

function withDetail(
  title: string,
  message: string,
  detail: string | null,
): ScanErrorDescription {
  return {
    title,
    message,
    detail: detail && detail !== message ? detail : null,
  };
}

/**
 * Map an intake error to friendly copy. Known API error codes get specific
 * guidance; the raw server message is preserved only as a secondary detail
 * and is limited to 300 characters.
 */
export function describeScanError(error: unknown): ScanErrorDescription {
  if (error instanceof ApiError) {
    const detail = serverDetail(error);
    switch (error.code) {
      case "PAYLOAD_TOO_LARGE":
        return withDetail(
          "Submission is too large",
          "The submitted scan exceeds the 1 MB total size limit. Remove some files or shorten the pasted code, then try again.",
          detail,
        );
      case "TOO_MANY_FILES":
        return withDetail(
          "Too many files",
          "A scan can include at most 20 files. Remove some files and try again.",
          detail,
        );
      case "UNSUPPORTED_FILE":
        return withDetail(
          "Unsupported file type",
          `Some files are not supported. Allowed extensions: ${SUPPORTED_EXTENSIONS_LABEL}. Remove unsupported files and try again.`,
          detail,
        );
      case "NO_SUPPORTED_FILES":
        return withDetail(
          "No supported files",
          `None of the submitted files use a supported extension. Allowed extensions: ${SUPPORTED_EXTENSIONS_LABEL}.`,
          detail,
        );
      case "BINARY_FILE":
        return withDetail(
          "Binary file not supported",
          "Submitted files must contain readable source text. Binary files cannot be analyzed.",
          detail,
        );
      case "DUPLICATE_FILENAME":
        return withDetail(
          "Duplicate filename",
          "Two submitted files share the same name. Use unique base filenames and try again.",
          detail,
        );
      case "EMPTY_SCAN":
        return withDetail(
          "Nothing to scan",
          "Add some source code or at least one source file before starting the scan.",
          detail,
        );
      case "ZIP_UNSUPPORTED":
      case "ZIP_UNSAFE":
        return withDetail(
          "ZIP archives are not supported",
          "Upload individual source files instead of a ZIP archive.",
          detail,
        );
      case "RATE_LIMITED":
        return withDetail(
          "Too many scan requests",
          "You are scanning too quickly. Wait a moment before starting another scan.",
          detail,
        );
      case "VALIDATION_ERROR":
        return {
          title: "Check the scan details",
          message:
            detail ??
            "Check the filename and submitted code, then try again.",
          detail: null,
        };
      case "NETWORK_ERROR":
        return {
          title: "Connection problem",
          message:
            "Unable to reach the server. Check your connection and try again.",
          detail: null,
        };
      case "UNAUTHENTICATED":
        return withDetail(
          "Session expired",
          "Your session has expired. Sign in again to start a scan.",
          detail,
        );
      case "FORBIDDEN":
        return withDetail(
          "Not allowed",
          "You do not have permission to start a scan.",
          detail,
        );
      default:
        return withDetail(
          "Scan could not be started",
          detail ?? "Something went wrong while starting the scan. Please try again.",
          null,
        );
    }
  }

  if (error instanceof Error && error.message.trim()) {
    const trimmed = error.message.trim();
    return {
      title: "Scan could not be started",
      message:
        trimmed.length <= MAX_DETAIL_LENGTH
          ? trimmed
          : "Something went wrong while starting the scan. Please try again.",
      detail: null,
    };
  }

  return {
    title: "Scan could not be started",
    message: "Something went wrong while starting the scan. Please try again.",
    detail: null,
  };
}
