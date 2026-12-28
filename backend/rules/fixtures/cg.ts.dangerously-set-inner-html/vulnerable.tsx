// Vulnerable fixture for cg.ts.dangerously-set-inner-html.
import React from "react";

export function Comment({ html }: { html: string }) {
  return <div dangerouslySetInnerHTML={{ __html: html }} />;
}
