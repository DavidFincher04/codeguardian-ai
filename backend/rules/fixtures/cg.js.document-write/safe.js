// Safe fixture for cg.js.document-write: write fixed markup only.
export function writeBanner() {
  document.write("<p>static</p>");
}
