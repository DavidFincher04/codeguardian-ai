import { describe, expect, it } from "vitest";

import {
  buildFilesFormData,
  buildPasteFormData,
  formatBytes,
  MAX_FILES,
  MAX_TOTAL_BYTES,
  validateFilename,
  validateIncomingFiles,
  validatePasteInput,
} from "../validation";

function fileOf(name: string, content = "print('hi')\n"): File {
  return new File([content], name, { type: "text/plain" });
}

describe("scan intake validation", () => {
  it("validates filenames: supported extension, base name only, no traversal", () => {
    expect(validateFilename("snippet.py")).toBeNull();
    expect(validateFilename("app.ts")).toBeNull();
    expect(validateFilename("")).toMatch(/Enter a filename/);
    expect(validateFilename("../secret.py")).toMatch(/path separators/);
    expect(validateFilename("..hidden.py")).toMatch(/cannot contain '\.\.'/);
    expect(validateFilename("src/app.py")).toMatch(/path separators/);
    expect(validateFilename("script")).toMatch(/Include a file extension/);
    expect(validateFilename("archive.zip")).toMatch(/Unsupported file type/);
  });

  it("requires a supported filename and non-empty content for paste", () => {
    expect(validatePasteInput("snippet.py", "print(1)")).toEqual({});
    const empty = validatePasteInput("", "   \n ");
    expect(empty.filename).toBeTruthy();
    expect(empty.content).toMatch(/Paste some source code/);
  });

  it("accepts supported files and rejects unsupported, duplicate, traversal, count and size limits", () => {
    const accepted = validateIncomingFiles(
      [],
      [fileOf("a.py"), fileOf("b.js")],
    );
    expect(accepted.nextFiles.map((file) => file.name)).toEqual([
      "a.py",
      "b.js",
    ]);
    expect(accepted.errors).toEqual([]);

    const duplicate = validateIncomingFiles([fileOf("a.py")], [fileOf("a.py")]);
    expect(duplicate.nextFiles).toHaveLength(1);
    expect(duplicate.errors[0]).toMatch(/already selected/);

    const bad = validateIncomingFiles(
      [],
      [fileOf("tool.exe"), fileOf("..evil.py"), fileOf("dir/a.py")],
    );
    expect(bad.nextFiles).toHaveLength(0);
    expect(bad.errors).toHaveLength(3);
    expect(bad.errors.join(" ")).toMatch(/Unsupported file type/);
    expect(bad.errors.join(" ")).toMatch(/cannot contain '\.\.'/);
    expect(bad.errors.join(" ")).toMatch(/path separators/);

    const twenty = Array.from({ length: MAX_FILES }, (_, index) =>
      fileOf(`f${index}.py`),
    );
    const tooMany = validateIncomingFiles(twenty, [fileOf("extra.py")]);
    expect(tooMany.nextFiles).toHaveLength(MAX_FILES);
    expect(tooMany.errors[0]).toMatch(/at most 20 files/);

    const huge = fileOf("huge.py", "x".repeat(MAX_TOTAL_BYTES + 1));
    const tooLarge = validateIncomingFiles([], [huge]);
    expect(tooLarge.nextFiles).toHaveLength(0);
    expect(tooLarge.errors[0]).toMatch(/total size limit/);
  });

  it("builds paste FormData with mode, filename and content", () => {
    const formData = buildPasteFormData("  snippet.py  ", "print(1)\n");
    expect(formData.get("mode")).toBe("paste");
    expect(formData.get("filename")).toBe("snippet.py");
    expect(formData.get("content")).toBe("print(1)\n");
  });

  it("builds files FormData with repeated files entries", () => {
    const formData = buildFilesFormData([fileOf("a.py"), fileOf("b.js")]);
    expect(formData.get("mode")).toBe("files");
    const files = formData.getAll("files");
    expect(files).toHaveLength(2);
    expect((files[0] as File).name).toBe("a.py");
    expect((files[1] as File).name).toBe("b.js");
  });

  it("formats byte sizes", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(MAX_TOTAL_BYTES)).toBe("1.00 MB");
  });
});
