// Vulnerable fixture for cg.js.child-process-dynamic.
const child_process = require("child_process");

export function runUserCommand(userCommand) {
  return child_process.exec(userCommand);
}
