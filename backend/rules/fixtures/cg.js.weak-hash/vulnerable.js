// Vulnerable fixture for cg.js.weak-hash.
const crypto = require("crypto");

export function weakHash(value) {
  return crypto.createHash("md5").update(value).digest("hex");
}
