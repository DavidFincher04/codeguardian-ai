/**
 * Supported scan file extensions and CodeMirror language helpers (owner W9).
 *
 * Mirrors the intake contract (docs/contracts/api.md): Python, JavaScript,
 * TypeScript, C and C++ source files with base-name-only filenames.
 */

import { cpp } from "@codemirror/lang-cpp";
import { javascript } from "@codemirror/lang-javascript";
import { python } from "@codemirror/lang-python";
import type { Extension } from "@codemirror/state";

import type { Language } from "@/lib/api/types";

export const SUPPORTED_EXTENSIONS = [
  ".py",
  ".js",
  ".jsx",
  ".ts",
  ".tsx",
  ".c",
  ".h",
  ".cpp",
  ".cc",
  ".cxx",
  ".hpp",
] as const;

/** Value for `<input type="file" accept="...">` and the extension hint. */
export const ACCEPTED_EXTENSIONS = SUPPORTED_EXTENSIONS.join(",");

export const SUPPORTED_EXTENSIONS_LABEL =
  ".py, .js, .jsx, .ts, .tsx, .c, .h, .cpp, .cc, .cxx, .hpp";

export const SUPPORTED_LANGUAGE_NAMES =
  "Python, JavaScript, TypeScript, C and C++";

export const LANGUAGE_LABELS: Readonly<Record<Language, string>> = {
  python: "Python",
  javascript: "JavaScript",
  typescript: "TypeScript",
  c: "C",
  cpp: "C++",
};

/** Lowercase extension including the leading dot, or null when absent. */
export function filenameExtension(filename: string): string | null {
  const base = filename.trim();
  const lastDot = base.lastIndexOf(".");
  if (lastDot <= 0 || lastDot === base.length - 1) {
    return null;
  }
  return base.slice(lastDot).toLowerCase();
}

export function isSupportedFilename(filename: string): boolean {
  const extension = filenameExtension(filename);
  return (
    extension !== null &&
    (SUPPORTED_EXTENSIONS as readonly string[]).includes(extension)
  );
}

/** Inferred backend language for a supported filename, or null. */
export function languageFromFilename(filename: string): Language | null {
  switch (filenameExtension(filename)) {
    case ".py":
      return "python";
    case ".js":
    case ".jsx":
      return "javascript";
    case ".ts":
    case ".tsx":
      return "typescript";
    case ".c":
    case ".h":
      return "c";
    case ".cpp":
    case ".cc":
    case ".cxx":
    case ".hpp":
      return "cpp";
    default:
      return null;
  }
}

/** CodeMirror 6 language extension list inferred from the filename. */
export function codeMirrorLanguageForFilename(filename: string): Extension[] {
  switch (filenameExtension(filename)) {
    case ".py":
      return [python()];
    case ".js":
    case ".jsx":
      return [javascript({ jsx: true })];
    case ".ts":
      return [javascript({ typescript: true })];
    case ".tsx":
      return [javascript({ typescript: true, jsx: true })];
    case ".c":
    case ".h":
    case ".cpp":
    case ".cc":
    case ".cxx":
    case ".hpp":
      return [cpp()];
    default:
      return [];
  }
}

/** CodeMirror 6 language extension list for a backend language enum. */
export function codeMirrorLanguageForLanguage(
  language: Language,
): Extension[] {
  switch (language) {
    case "python":
      return [python()];
    case "javascript":
      return [javascript({ jsx: true })];
    case "typescript":
      return [javascript({ typescript: true, jsx: true })];
    case "c":
    case "cpp":
      return [cpp()];
  }
}
