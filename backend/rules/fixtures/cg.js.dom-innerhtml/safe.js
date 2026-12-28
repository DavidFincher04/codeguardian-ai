// Safe fixture for cg.js.dom-innerhtml: assign text instead of HTML.
export function renderComment(container, userInput) {
  container.textContent = userInput;
  container.innerHTML = "<p>static</p>";
  return container;
}
