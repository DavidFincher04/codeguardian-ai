// Intentionally insecure JavaScript sample for CodeGuardian AI demos and tests.
// These are textbook insecure patterns, not real secrets, and are never executed.

import crypto from "crypto";

const DEMO_API_SECRET = "demo-only-not-a-real-secret";

export function renderComment(container, userInput) {
  // CWE-79: untrusted text written as HTML.
  container.innerHTML = userInput;
  return container;
}

export function runExpression(userInput) {
  // CWE-95: code supplied by the caller is executed.
  return eval(userInput);
}

export function weakHash(value) {
  // CWE-328: MD5 is not collision resistant.
  return crypto.createHash("md5").update(value).digest("hex");
}

export function getDemoSecret() {
  // CWE-798: hardcoded demo credential (not a real secret).
  return DEMO_API_SECRET;
}
