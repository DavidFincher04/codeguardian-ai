// Safe fixture for cg.js.child-process-dynamic: fixed binary and arguments.
const child_process = require("child_process");

export function listDirectory() {
  return child_process.execFile("ls", ["-la"]);
}
