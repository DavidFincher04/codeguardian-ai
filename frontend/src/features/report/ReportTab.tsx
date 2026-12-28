/** Report tab placeholder (W0; owner W11). */
export interface ReportTabProps {
  scanId: string;
}

export function ReportTab({ scanId }: ReportTabProps) {
  return (
    <section>
      <h2>Scan report</h2>
      <p>Scan {scanId}</p>
      <p>Placeholder component — implemented by W11.</p>
    </section>
  );
}
