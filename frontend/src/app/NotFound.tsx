import { Link, useLocation } from "react-router-dom";

/** Catch-all page for unknown routes (owner W8). */
export function NotFound() {
  const location = useLocation();
  return (
    <div className="cg-not-found">
      <p className="cg-not-found__code" aria-hidden="true">
        404
      </p>
      <h1 className="cg-not-found__title">Page not found</h1>
      <p className="cg-not-found__body">
        We could not find <code>{location.pathname}</code>. The link may be
        out of date, or the page may have moved.
      </p>
      <div className="cg-not-found__actions">
        <Link className="cg-btn cg-btn--primary" to="/">
          Back to home
        </Link>
        <Link className="cg-btn cg-btn--secondary" to="/app">
          Open dashboard
        </Link>
      </div>
    </div>
  );
}
