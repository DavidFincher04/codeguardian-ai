// Intentionally insecure TypeScript sample for CodeGuardian AI demos and tests.
// Textbook insecure patterns, never executed.

export function renderBio(element: HTMLElement, bio: string): void {
  // CWE-79: untrusted text written as HTML.
  element.innerHTML = bio;
}

export function parseConfig(raw: string): unknown {
  // CWE-95: code supplied by the caller is executed.
  return eval(raw);
}

export function sanitizeLabel(label: string): string {
  return label.replace(/[<>]/g, "");
}
