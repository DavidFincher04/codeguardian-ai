// Safe fixture for cg.js.hardcoded-secret: read the value from the environment.
export function authHeader() {
  const apiSecret = process.env.CG_API_SECRET;
  return { Authorization: `Bearer ${apiSecret}` };
}
