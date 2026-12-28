// Vulnerable fixture for cg.js.new-function.
export function compile(userInput) {
  return new Function("return " + userInput)();
}
