// Safe fixture for cg.js.eval: parse data instead of executing it.
export function parseExpression(raw) {
  return JSON.parse(raw);
}
