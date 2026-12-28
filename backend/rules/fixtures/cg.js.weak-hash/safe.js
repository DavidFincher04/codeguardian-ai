// Safe fixture for cg.js.weak-hash: SHA-256 is collision resistant.
const crypto = require("crypto");

export function strongHash(value) {
  return crypto.createHash("sha256").update(value).digest("hex");
}
