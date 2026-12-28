// Safe fixture for cg.js.new-function: a fixed literal function body.
export function one() {
  return new Function("return 1")();
}
