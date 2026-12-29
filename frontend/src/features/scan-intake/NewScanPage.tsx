import {
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from "react";
import { useNavigate } from "react-router-dom";
import CodeMirror, { EditorView, type ReactCodeMirrorRef } from "@uiw/react-codemirror";
import type { Extension } from "@codemirror/state";

import { Alert, Button, PageHeader, Tabs } from "@/components/ui";
import { api } from "@/lib/api";

import {
  ACCEPTED_EXTENSIONS,
  codeMirrorLanguageForFilename,
  isSupportedFilename,
  LANGUAGE_LABELS,
  languageFromFilename,
  SUPPORTED_EXTENSIONS_LABEL,
  SUPPORTED_LANGUAGE_NAMES,
} from "./languages";
import styles from "./NewScanPage.module.css";
import { describeScanError, type ScanErrorDescription } from "./scanErrors";
import {
  buildFilesFormData,
  buildPasteFormData,
  formatBytes,
  MAX_FILES,
  MAX_TOTAL_BYTES,
  PASTE_DEFAULT_FILENAME,
  validateFilename,
  validateIncomingFiles,
  validatePasteInput,
} from "./validation";

type IntakeTab = "paste" | "files";

const PASTE_TAB: IntakeTab = "paste";
const FILES_TAB: IntakeTab = "files";

function toIntakeTab(value: string): IntakeTab {
  return value === FILES_TAB ? FILES_TAB : PASTE_TAB;
}

export function NewScanPage() {
  const navigate = useNavigate();
  const idPrefix = useId().replace(/:/g, "");
  const [activeTab, setActiveTab] = useState<IntakeTab>(PASTE_TAB);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<ScanErrorDescription | null>(null);
  const errorAlertRef = useRef<HTMLDivElement>(null);

  // Paste code state
  const [filename, setFilename] = useState(PASTE_DEFAULT_FILENAME);
  const [content, setContent] = useState("");
  const [contentError, setContentError] = useState<string | undefined>(undefined);
  const filenameRef = useRef<HTMLInputElement>(null);
  const editorRef = useRef<ReactCodeMirrorRef>(null);

  // Upload files state
  const [files, setFiles] = useState<File[]>([]);
  const [fileErrors, setFileErrors] = useState<string[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (submitError) {
      errorAlertRef.current?.focus();
    }
  }, [submitError]);

  const filenameId = `${idPrefix}-filename`;
  const filenameErrorId = `${idPrefix}-filename-error`;
  const filenameHintId = `${idPrefix}-filename-hint`;
  const contentErrorId = `${idPrefix}-content-error`;
  const fileInputId = `${idPrefix}-files`;

  const liveFilenameError = validateFilename(filename);
  const inferredLanguage = languageFromFilename(filename);

  const editorExtensions = useMemo<Extension[]>(
    () => [
      ...codeMirrorLanguageForFilename(filename),
      EditorView.contentAttributes.of({ "aria-label": "Source code" }),
    ],
    [filename],
  );

  const totalSelectedBytes = useMemo(
    () => files.reduce((sum, file) => sum + file.size, 0),
    [files],
  );

  const handleTabChange = (value: string) => {
    const nextTab = toIntakeTab(value);
    setActiveTab(nextTab);
    setSubmitError(null);
    setFileErrors([]);
  };

  const handlePasteSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }
    setSubmitError(null);
    const errors = validatePasteInput(filename, content);
    setContentError(errors.content);
    if (errors.filename) {
      filenameRef.current?.focus();
      return;
    }
    if (errors.content) {
      editorRef.current?.view?.focus();
      return;
    }

    setIsSubmitting(true);
    try {
      const accepted = await api.scans.create(
        buildPasteFormData(filename, content),
      );
      navigate(`/app/scans/${accepted.id}`);
    } catch (error) {
      setSubmitError(describeScanError(error));
    } finally {
      setIsSubmitting(false);
    }
  };

  const addFiles = (incoming: File[]) => {
    if (incoming.length === 0) {
      return;
    }
    setSubmitError(null);
    setFileErrors([]);
    const result = validateIncomingFiles(files, incoming);
    setFiles(result.nextFiles);
    setFileErrors(result.errors);
  };

  const handleFileInputChange = (event: ChangeEvent<HTMLInputElement>) => {
    const selected = Array.from(event.currentTarget.files ?? []);
    // Allow picking the same file again after removing it.
    event.currentTarget.value = "";
    addFiles(selected);
  };

  const handleDragEnter = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(true);
  };

  const handleDragOver = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (event.dataTransfer) {
      event.dataTransfer.dropEffect = "copy";
    }
    setIsDragging(true);
  };

  const handleDragLeave = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    if (event.currentTarget.contains(event.relatedTarget as Node | null)) {
      return;
    }
    setIsDragging(false);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDragging(false);
    const dropped = Array.from(event.dataTransfer?.files ?? []);
    addFiles(dropped);
  };

  const removeFile = (index: number) => {
    setFiles((previous) => previous.filter((_, fileIndex) => fileIndex !== index));
    setFileErrors([]);
  };

  const handleFilesSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isSubmitting) {
      return;
    }
    setSubmitError(null);
    if (files.length === 0) {
      setFileErrors(["Add at least one source file before starting the scan."]);
      fileInputRef.current?.focus();
      return;
    }

    setIsSubmitting(true);
    try {
      const accepted = await api.scans.create(buildFilesFormData(files));
      navigate(`/app/scans/${accepted.id}`);
    } catch (error) {
      setSubmitError(describeScanError(error));
    } finally {
      setIsSubmitting(false);
    }
  };

  const renderSubmitError = () =>
    submitError ? (
      <Alert
        ref={errorAlertRef}
        tabIndex={-1}
        variant="error"
        title={submitError.title}
        className={styles.submitError}
      >
        <p className={styles.alertMessage}>{submitError.message}</p>
        {submitError.detail && (
          <p className={styles.alertDetail}>Server detail: {submitError.detail}</p>
        )}
      </Alert>
    ) : null;

  const pasteForm = (
    <form className="cg-form" onSubmit={handlePasteSubmit} noValidate>
      {renderSubmitError()}

      <div className="cg-field">
        <label className="cg-field__label" htmlFor={filenameId}>
          Filename
        </label>
        <input
          ref={filenameRef}
          id={filenameId}
          name="filename"
          type="text"
          className="cg-input"
          value={filename}
          spellCheck={false}
          autoComplete="off"
          disabled={isSubmitting}
          aria-invalid={liveFilenameError ? true : undefined}
          aria-describedby={`${filenameHintId}${
            liveFilenameError ? ` ${filenameErrorId}` : ""
          }`}
          onChange={(event) => {
            setFilename(event.target.value);
          }}
        />
        <p id={filenameHintId} className="cg-field__hint">
          {inferredLanguage
            ? `Detected language: ${LANGUAGE_LABELS[inferredLanguage]}. `
            : "Language is inferred from the filename extension. "}
          Default is <code>{PASTE_DEFAULT_FILENAME}</code>. Supported extensions:{" "}
          {SUPPORTED_EXTENSIONS_LABEL}.
        </p>
        {liveFilenameError && (
          <p id={filenameErrorId} className="cg-field__error" role="alert">
            {liveFilenameError}
          </p>
        )}
      </div>

      <div className={styles.editorField}>
        <div className={styles.editorHeader}>
          <span className="cg-field__label">Code</span>
          <span className={styles.editorMeta}>
            {inferredLanguage
              ? `Language: ${LANGUAGE_LABELS[inferredLanguage]}`
              : "Plain text"}
          </span>
        </div>
        <div
          className={styles.editorShell}
          data-invalid={contentError ? "true" : undefined}
        >
          <CodeMirror
            ref={editorRef}
            value={content}
            onChange={(value) => {
              setContent(value);
              if (contentError) {
                setContentError(undefined);
              }
            }}
            extensions={editorExtensions}
            theme="light"
            height="320px"
            placeholder="Paste or type source code here…"
            editable={!isSubmitting}
            basicSetup={{
              lineNumbers: true,
              foldGutter: false,
              highlightActiveLine: true,
              autocompletion: false,
              searchKeymap: false,
            }}
          />
        </div>
        {contentError && (
          <p
            id={contentErrorId}
            className="cg-field__error"
            role="alert"
          >
            {contentError}
          </p>
        )}
      </div>

      <div className={styles.formActions}>
        <Button type="submit" size="lg" isLoading={isSubmitting}>
          {isSubmitting ? "Starting scan…" : "Start scan"}
        </Button>
        <p className={styles.actionHint}>
          One source snippet per scan. Submitted code is never executed or
          compiled.
        </p>
      </div>
    </form>
  );

  const filesForm = (
    <form className="cg-form" onSubmit={handleFilesSubmit} noValidate>
      {renderSubmitError()}

      <div
        className={styles.dropzone}
        data-dragging={isDragging ? "true" : undefined}
        onDragEnter={handleDragEnter}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        <p className={styles.dropzoneTitle}>Drag and drop source files here</p>
        <p className={styles.dropzoneHint}>
          or choose files from your computer. Up to {MAX_FILES} files,{" "}
          {formatBytes(MAX_TOTAL_BYTES)} total.
        </p>
        <input
          ref={fileInputRef}
          id={fileInputId}
          name="files"
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS}
          className="cg-visually-hidden"
          onChange={handleFileInputChange}
          disabled={isSubmitting}
        />
        <label
          htmlFor={fileInputId}
          className={`cg-btn cg-btn--secondary cg-btn--md ${styles.chooseButton}`}
          aria-disabled={isSubmitting || undefined}
        >
          Choose files
        </label>
        <p className={styles.dropzoneHint}>
          Accepted extensions: {SUPPORTED_EXTENSIONS_LABEL}. ZIP archives are not
          supported.
        </p>
      </div>

      {fileErrors.length > 0 && (
        <Alert
          variant="error"
          title="Some files were not added"
          className={styles.submitError}
        >
          <ul className={styles.errorList}>
            {fileErrors.map((message, index) => (
              <li key={`${index}-${message}`}>{message}</li>
            ))}
          </ul>
        </Alert>
      )}

      {files.length > 0 && (
        <div className={styles.selectedFiles}>
          <div className={styles.selectedHeader}>
            <h2 className={styles.selectedTitle}>Selected files</h2>
            <p className={styles.selectedSummary}>
              {files.length} of {MAX_FILES} files ·{" "}
              {formatBytes(totalSelectedBytes)} of {formatBytes(MAX_TOTAL_BYTES)}
            </p>
          </div>
          <ul className={styles.fileList} aria-label="Selected files">
            {files.map((file, index) => {
              const language = languageFromFilename(file.name);
              return (
                <li key={`${file.name}-${file.size}`} className={styles.fileRow}>
                  <div className={styles.fileInfo}>
                    <span className={styles.fileName}>{file.name}</span>
                    <span className={styles.fileMeta}>
                      {language ? LANGUAGE_LABELS[language] : "Text"} ·{" "}
                      {formatBytes(file.size)}
                      {!isSupportedFilename(file.name) && " · Unsupported"}
                    </span>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={isSubmitting}
                    aria-label={`Remove ${file.name}`}
                    onClick={() => removeFile(index)}
                  >
                    Remove
                  </Button>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      <div className={styles.formActions}>
        <Button type="submit" size="lg" isLoading={isSubmitting}>
          {isSubmitting ? "Starting scan…" : "Start scan"}
        </Button>
        <p className={styles.actionHint}>
          All selected files are submitted together as one scan.
        </p>
      </div>
    </form>
  );

  return (
    <div className={styles.page}>
      <PageHeader
        eyebrow="Scan intake"
        title="New scan"
        description={`Paste a source snippet or upload source files. Supported languages: ${SUPPORTED_LANGUAGE_NAMES}.`}
      />

      <Alert variant="info" title="Analysis note">
        Submitted code is analyzed as text only; it is never executed or
        compiled. Static analysis (Bandit and Semgrep) plus CodeGuardian AI's
        function-level risk model review the source you provide.
      </Alert>

      <Tabs
        ariaLabel="Scan input method"
        idPrefix={`${idPrefix}-intake`}
        value={activeTab}
        onChange={handleTabChange}
        tabs={[
          { id: PASTE_TAB, label: "Paste code", content: pasteForm },
          { id: FILES_TAB, label: "Upload files", content: filesForm },
        ]}
      />
    </div>
  );
}
