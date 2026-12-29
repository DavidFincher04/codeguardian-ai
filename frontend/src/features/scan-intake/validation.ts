/**
 * Client-side scan intake validation (owner W9).
 *
 * Limits mirror docs/contracts/api.md §POST /scans:
 * - at most 20 files per scan
 * - at most 1,048,576 bytes (1 MB) total
 * - allowed source extensions only
 * - base-name-only filenames (no path separators or `..`)
 * - no duplicate filenames
 */

import {
  filenameExtension,
  isSupportedFilename,
  SUPPORTED_EXTENSIONS_LABEL,
} from "./languages";

export const MAX_FILES = 20;
export const MAX_TOTAL_BYTES = 1_048_576; // 1 MB
export const PASTE_DEFAULT_FILENAME = "snippet.py";

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) {
    return "0 B";
  }
  if (bytes < 1024) {
    return `${bytes} B`;
  }
  if (bytes < 1024 * 1024) {
    const kb = bytes / 1024;
    return `${kb >= 10 ? Math.round(kb) : kb.toFixed(1)} KB`;
  }
  const mb = bytes / (1024 * 1024);
  return `${mb.toFixed(2)} MB`;
}

/** Returns a validation message for a filename, or null when valid. */
export function validateFilename(filename: string): string | null {
  const trimmed = filename.trim();
  if (!trimmed) {
    return "Enter a filename with a supported extension.";
  }
  if (/[\\/]/.test(trimmed)) {
    return "Filenames must be base names only and cannot contain path separators.";
  }
  if (trimmed.includes("..")) {
    return "Filenames cannot contain '..'.";
  }
  if (!filenameExtension(trimmed)) {
    return `Include a file extension. Supported extensions: ${SUPPORTED_EXTENSIONS_LABEL}.`;
  }
  if (!isSupportedFilename(trimmed)) {
    return `Unsupported file type. Supported extensions: ${SUPPORTED_EXTENSIONS_LABEL}.`;
  }
  return null;
}

export interface PasteValidationErrors {
  filename?: string;
  content?: string;
}

export function validatePasteInput(
  filename: string,
  content: string,
): PasteValidationErrors {
  const errors: PasteValidationErrors = {};
  const filenameError = validateFilename(filename);
  if (filenameError) {
    errors.filename = filenameError;
  }
  if (content.trim().length === 0) {
    errors.content = "Paste some source code before starting the scan.";
  }
  return errors;
}

export interface FilesValidationResult {
  /** Existing files followed by the accepted subset of incoming files. */
  nextFiles: File[];
  /** Human-readable reasons for each rejected incoming file. */
  errors: string[];
}

function totalBytes(files: File[]): number {
  return files.reduce((sum, file) => sum + file.size, 0);
}

/**
 * Validate incoming files against the already-selected list. Valid files are
 * appended in order; rejected files produce one message each.
 */
export function validateIncomingFiles(
  existing: File[],
  incoming: File[],
): FilesValidationResult {
  const nextFiles = [...existing];
  const errors: string[] = [];

  for (const file of incoming) {
    const name = file.name;
    const filenameError = validateFilename(name);
    if (filenameError) {
      errors.push(`${name || "Unnamed file"}: ${filenameError}`);
      continue;
    }
    if (nextFiles.some((existingFile) => existingFile.name === name)) {
      errors.push(`${name}: a file with this name is already selected.`);
      continue;
    }
    if (nextFiles.length >= MAX_FILES) {
      errors.push(
        `${name}: a scan can include at most ${MAX_FILES} files. Remove a file before adding more.`,
      );
      continue;
    }
    if (totalBytes(nextFiles) + file.size > MAX_TOTAL_BYTES) {
      errors.push(
        `${name}: adding this file would exceed the 1 MB (${MAX_TOTAL_BYTES.toLocaleString(
          "en-US",
        )} bytes) total size limit.`,
      );
      continue;
    }
    nextFiles.push(file);
  }

  return { nextFiles, errors };
}

export function buildPasteFormData(filename: string, content: string): FormData {
  const formData = new FormData();
  formData.append("mode", "paste");
  formData.append("filename", filename.trim());
  formData.append("content", content);
  return formData;
}

export function buildFilesFormData(files: File[]): FormData {
  const formData = new FormData();
  formData.append("mode", "files");
  for (const file of files) {
    formData.append("files", file, file.name);
  }
  return formData;
}
