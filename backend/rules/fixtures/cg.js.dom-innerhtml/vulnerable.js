// Vulnerable fixture for cg.js.dom-innerhtml.
export function renderComment(container, userInput) {
  container.innerHTML = userInput;
  return container;
}
