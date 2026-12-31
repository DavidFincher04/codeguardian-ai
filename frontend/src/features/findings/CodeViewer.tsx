import { useEffect, useMemo, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import CodeMirror from "@uiw/react-codemirror";
import { cpp } from "@codemirror/lang-cpp";
import { css as cssLanguage } from "@codemirror/lang-css";
import { html as htmlLanguage } from "@codemirror/lang-html";
import { javascript } from "@codemirror/lang-javascript";
import { json as jsonLanguage } from "@codemirror/lang-json";
import { python } from "@codemirror/lang-python";
import { HighlightStyle, syntaxHighlighting } from "@codemirror/language";
import { EditorState, Text, type Extension, type Range } from "@codemirror/state";
import {
  Decoration,
  EditorView,
  GutterMarker,
  gutter,
} from "@codemirror/view";
import { tags } from "@lezer/highlight";

import { ErrorState, Spinner } from "@/components/ui";
import { api, queryKeys } from "@/lib/api";
import type { Language } from "@/lib/api/types";

import { formatLineRange } from "./format";
import styles from "./FindingDetail.module.css";

export interface CodeViewerProps {
  scanId: string;
  fileId: string;
  filename: string;
  language: Language;
  startLine: number | null;
  endLine: number | null;
}

interface HighlightRange {
  start: number;
  end: number;
}

function languageExtensionsForFile(
  filename: string,
  language: Language,
): Extension[] {
  const lower = filename.toLowerCase();
  if (lower.endsWith(".html") || lower.endsWith(".htm")) {
    return [htmlLanguage()];
  }
  if (lower.endsWith(".css")) {
    return [cssLanguage()];
  }
  if (lower.endsWith(".json")) {
    return [jsonLanguage()];
  }
  if (lower.endsWith(".py")) {
    return [python()];
  }
  if (lower.endsWith(".jsx")) {
    return [javascript({ jsx: true })];
  }
  if (
    lower.endsWith(".js") ||
    lower.endsWith(".mjs") ||
    lower.endsWith(".cjs")
  ) {
    return [javascript()];
  }
  if (lower.endsWith(".tsx")) {
    return [javascript({ typescript: true, jsx: true })];
  }
  if (lower.endsWith(".ts")) {
    return [javascript({ typescript: true })];
  }
  if (
    lower.endsWith(".c") ||
    lower.endsWith(".h") ||
    lower.endsWith(".cpp") ||
    lower.endsWith(".cc") ||
    lower.endsWith(".cxx") ||
    lower.endsWith(".hpp")
  ) {
    return [cpp()];
  }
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
    default:
      return [];
  }
}

/**
 * Clamp a finding's 1-based start/end line range to the file's actual lines.
 * Returns null when the finding has no line information.
 */
export function clampLineRange(
  content: string,
  startLine: number | null,
  endLine: number | null,
): HighlightRange | null {
  if (startLine === null || !Number.isFinite(startLine)) {
    return null;
  }
  const lineCount = Text.of(content.split(/\r\n?|\n/)).lines;
  if (lineCount <= 0) {
    return null;
  }
  const rawStart = Math.trunc(startLine);
  const rawEnd =
    endLine !== null && Number.isFinite(endLine)
      ? Math.trunc(endLine)
      : rawStart;
  const lower = Math.min(rawStart, rawEnd);
  const upper = Math.max(rawStart, rawEnd);
  return {
    start: Math.min(Math.max(1, lower), lineCount),
    end: Math.min(Math.max(1, upper), lineCount),
  };
}

class HighlightMarker extends GutterMarker {
  toDOM(): Node {
    const marker = document.createElement("span");
    marker.className = styles.gutterMarker;
    marker.setAttribute("data-line-marker", "true");
    marker.setAttribute("aria-hidden", "true");
    marker.textContent = "\u25cf";
    return marker;
  }
}

class GutterSpacer extends GutterMarker {
  toDOM(): Node {
    const spacer = document.createElement("span");
    spacer.textContent = "\u25cf";
    spacer.style.visibility = "hidden";
    spacer.setAttribute("aria-hidden", "true");
    return spacer;
  }
}

const highlightMarker = new HighlightMarker();
const gutterSpacer = new GutterSpacer();

// Accessible dark CodeMirror theme. The bundled One Dark palette falls below
// WCAG AA contrast on the dark background (e.g. #e06c75 is 4.38:1 and the
// #7d8799 comment grey is 3.86:1), and the finding highlight tint lowers it
// further. These colours stay above 4.5:1 on both #0f172a and the highlighted
// line blend while preserving the syntax-colour hierarchy.
const codeTheme = EditorView.theme(
  {
    "&": {
      color: "#e2e8f0",
      backgroundColor: "#0f172a",
    },
    ".cm-content": {
      caretColor: "#facc15",
    },
    ".cm-gutters": {
      backgroundColor: "#0f172a",
      color: "#94a3b8",
      border: "none",
    },
    ".cm-activeLineGutter": {
      backgroundColor: "transparent",
    },
    "&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground, .cm-selectionBackground, .cm-content ::selection":
      {
        backgroundColor: "#334155",
      },
  },
  { dark: true },
);

const codeHighlightStyle = HighlightStyle.define([
  { tag: tags.keyword, color: "#c4b5fd" },
  {
    tag: [
      tags.name,
      tags.deleted,
      tags.character,
      tags.propertyName,
      tags.macroName,
    ],
    color: "#fda4af",
  },
  {
    tag: [tags.function(tags.variableName), tags.labelName],
    color: "#93c5fd",
  },
  {
    tag: [
      tags.color,
      tags.constant(tags.name),
      tags.standard(tags.name),
    ],
    color: "#fbbf24",
  },
  { tag: [tags.definition(tags.name), tags.separator], color: "#e2e8f0" },
  {
    tag: [
      tags.typeName,
      tags.className,
      tags.number,
      tags.changed,
      tags.annotation,
      tags.modifier,
      tags.self,
      tags.namespace,
    ],
    color: "#7dd3fc",
  },
  {
    tag: [
      tags.operator,
      tags.operatorKeyword,
      tags.url,
      tags.escape,
      tags.regexp,
      tags.link,
      tags.special(tags.string),
    ],
    color: "#cbd5e1",
  },
  { tag: [tags.meta, tags.comment], color: "#94a3b8" },
  { tag: tags.strong, fontWeight: "bold" },
  { tag: tags.emphasis, fontStyle: "italic" },
  { tag: tags.strikethrough, textDecoration: "line-through" },
  { tag: tags.link, color: "#94a3b8", textDecoration: "underline" },
  { tag: tags.heading, fontWeight: "bold", color: "#fda4af" },
  { tag: [tags.atom, tags.bool, tags.special(tags.variableName)], color: "#fbbf24" },
  {
    tag: [tags.processingInstruction, tags.string, tags.inserted],
    color: "#86efac",
  },
  { tag: tags.invalid, color: "#fca5a5" },
]);

function scrollToLine(view: EditorView, lineNumber: number) {
  const clamped = Math.min(Math.max(1, lineNumber), view.state.doc.lines);
  const line = view.state.doc.line(clamped);
  view.dispatch({
    effects: EditorView.scrollIntoView(line.from, { y: "center" }),
  });
}

/**
 * Read-only dark CodeMirror 6 viewer for finding source context. Fetches the
 * file list (including content) from `GET /scans/{id}/files` and highlights
 * the finding's line range with a marker gutter.
 */
export function CodeViewer({
  scanId,
  fileId,
  filename,
  language,
  startLine,
  endLine,
}: CodeViewerProps) {
  const viewRef = useRef<EditorView | null>(null);

  const filesQuery = useQuery({
    queryKey: queryKeys.files.list(scanId),
    queryFn: () => api.scans.files(scanId),
    enabled: Boolean(scanId),
  });

  const file = filesQuery.data?.items.find((item) => item.id === fileId) ?? null;
  const content = file?.content ?? "";

  const highlight = useMemo<HighlightRange | null>(
    () => (file ? clampLineRange(content, startLine, endLine) : null),
    [content, file, startLine, endLine],
  );

  const extensions = useMemo<Extension[]>(() => {
    const list: Extension[] = [
      EditorState.readOnly.of(true),
      EditorView.editable.of(false),
      EditorView.contentAttributes.of({
        "aria-label": `Source code for ${filename}`,
        "aria-readonly": "true",
      }),
      syntaxHighlighting(codeHighlightStyle),
      ...languageExtensionsForFile(filename, language),
    ];

    if (!file || !highlight) {
      return list;
    }

    const text = Text.of(content.split(/\r\n?|\n/));
    const ranges: Range<Decoration>[] = [];
    for (
      let lineNumber = highlight.start;
      lineNumber <= highlight.end;
      lineNumber += 1
    ) {
      if (lineNumber > text.lines) {
        break;
      }
      const line = text.line(lineNumber);
      ranges.push(
        Decoration.line({
          class: styles.highlightedLine,
          attributes: { "data-highlighted": "true" },
        }).range(line.from),
      );
    }
    list.push(EditorView.decorations.of(Decoration.set(ranges, true)));
    list.push(
      gutter({
        class: styles.markerGutter,
        lineMarker: (view, line) => {
          const lineNumber = view.state.doc.lineAt(line.from).number;
          return lineNumber >= highlight.start && lineNumber <= highlight.end
            ? highlightMarker
            : null;
        },
        initialSpacer: () => gutterSpacer,
      }),
    );
    return list;
  }, [content, file, filename, highlight, language]);

  useEffect(() => {
    const view = viewRef.current;
    if (!view || !highlight) {
      return;
    }
    scrollToLine(view, highlight.start);
  }, [content, highlight]);

  const handleCreateEditor = (view: EditorView) => {
    viewRef.current = view;
    // Read-only CodeMirror content is not focusable, so make the scrollable
    // code region keyboard reachable for scrolling and screen-reader users.
    view.scrollDOM.tabIndex = 0;
    view.scrollDOM.setAttribute("role", "region");
    view.scrollDOM.setAttribute("aria-label", `Code viewer for ${filename}`);
    if (highlight) {
      scrollToLine(view, highlight.start);
    }
  };

  return (
    <section className={styles.codeSection} aria-label="Highlighted source code">
      <header className={styles.codeHeader}>
        <div>
          <p className={styles.codeTitle}>Source code</p>
          <p className={styles.codeFile}>
            <code>{filename}</code>
            {startLine !== null && (
              <span className={styles.codeLineRange}>
                {formatLineRange(startLine, endLine)}
              </span>
            )}
          </p>
        </div>
      </header>

      {filesQuery.isPending ? (
        <div className={styles.codeState} role="status">
          <Spinner size="sm" label="Loading source code" />
          <p>Loading source code...</p>
        </div>
      ) : filesQuery.isError ? (
        <div className={styles.codeError}>
          <ErrorState
            title="Could not load source code"
            error={filesQuery.error}
            onRetry={() => {
              void filesQuery.refetch();
            }}
          />
        </div>
      ) : !file ? (
        <div className={styles.codeState}>
          <p>Source code for {filename} is not available.</p>
        </div>
      ) : (
        <div className={styles.codeFrame}>
          <CodeMirror
            key={file.id}
            value={content}
            height="340px"
            theme={codeTheme}
            readOnly
            editable={false}
            basicSetup={{
              lineNumbers: true,
              foldGutter: false,
              highlightActiveLine: false,
              highlightActiveLineGutter: false,
              autocompletion: false,
            }}
            extensions={extensions}
            onCreateEditor={handleCreateEditor}
          />
        </div>
      )}
    </section>
  );
}
