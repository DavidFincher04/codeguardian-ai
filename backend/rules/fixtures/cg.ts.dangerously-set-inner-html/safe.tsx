// Safe fixture for cg.ts.dangerously-set-inner-html: render text with JSX.
import React from "react";

export function Comment({ text }: { text: string }) {
  return <div>{text}</div>;
}
