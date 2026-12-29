import { Link, useParams, useSearchParams } from "react-router-dom";

import { EmptyState, PageHeader } from "@/components/ui";

import { GraphTab } from "./GraphTab";
import styles from "./graph.module.css";

/**
 * Full-page Graph Explorer route (`/app/scans/:id/graph`).
 *
 * Renders inside the app shell's `<main id="main">`; the page header (and its
 * `<h1>Graph Explorer</h1>`) renders immediately while the tab loads data.
 * The optional `?function=` query parameter selects a function and is kept in
 * sync when the user changes the picker, so links are shareable and survive a
 * reload.
 */
export function GraphExplorerPage() {
  const { id } = useParams<{ id: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const functionId = searchParams.get("function") ?? undefined;

  function handleFunctionChange(nextFunctionId: string) {
    const next = new URLSearchParams(searchParams);
    next.set("function", nextFunctionId);
    setSearchParams(next, { replace: true });
  }

  if (!id) {
    return (
      <div className={styles["cg-graph-tab"]}>
        <PageHeader
          eyebrow="CAG"
          title="Graph Explorer"
          description="Inspect a function's CAG graph: node kinds, edge types, attention weights and details."
        />
        <div className={styles["cg-graph-not-found"]}>
          <EmptyState
            headingLevel={2}
            title="Scan not found"
            description="No scan id was provided in the URL."
            action={<Link to="/app">Back to dashboard</Link>}
          />
        </div>
      </div>
    );
  }

  return (
    <div className={styles["cg-graph-tab"]}>
      <PageHeader
        eyebrow="CAG"
        title="Graph Explorer"
        description="Inspect a function's CAG graph: node kinds, edge types, attention weights and details."
      />
      <p className={styles["cg-graph-page__back"]}>
        <Link to={`/app/scans/${encodeURIComponent(id)}`}>
          {"\u2190"} Back to scan workspace
        </Link>
      </p>
      <GraphTab
        scanId={id}
        functionId={functionId}
        onFunctionChange={handleFunctionChange}
      />
    </div>
  );
}
