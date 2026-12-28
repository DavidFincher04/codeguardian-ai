/** Graph tab placeholder (W0; owner W10). */
export interface GraphTabProps {
  scanId: string;
  functionId?: string;
}

export function GraphTab({ scanId, functionId }: GraphTabProps) {
  return (
    <section>
      <h2>Function graph</h2>
      <p>
        Scan {scanId}
        {functionId ? ` — function ${functionId}` : ""}
      </p>
      <p>Placeholder component — implemented by W10.</p>
    </section>
  );
}
