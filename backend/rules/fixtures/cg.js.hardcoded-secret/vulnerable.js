// Vulnerable fixture for cg.js.hardcoded-secret.
export const API_SECRET = "sk-demo-0123456789abcdef";

export function authHeader() {
  return { Authorization: `Bearer ${API_SECRET}` };
}
