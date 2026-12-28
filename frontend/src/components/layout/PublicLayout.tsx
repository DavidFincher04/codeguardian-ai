import { Link, NavLink, Outlet } from "react-router-dom";

import { BrandMark } from "./BrandMark";

/** Minimal shared header/footer for public pages and auth pages. */
export function PublicLayout() {
  return (
    <div className="cg-public-layout">
      <a className="cg-skip-link" href="#main">
        Skip to main content
      </a>
      <header className="cg-public-header">
        <div className="cg-container cg-public-header__inner">
          <Link className="cg-brand" to="/" aria-label="CodeGuardian AI home">
            <BrandMark />
            <span>CodeGuardian AI</span>
          </Link>
          <nav className="cg-public-nav" aria-label="Primary">
            <NavLink to="/methodology">Methodology</NavLink>
            <Link to="/login">Sign in</Link>
            <Link className="cg-btn cg-btn--primary cg-btn--sm" to="/register">
              Create account
            </Link>
          </nav>
        </div>
      </header>
      <main id="main" className="cg-public-main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="cg-public-footer">
        <div className="cg-container cg-public-footer__inner">
          <p>
            CodeGuardian AI — SAST evidence, graph-based risk triage and
            deterministic explanations.
          </p>
          <div className="cg-public-footer__links">
            <Link to="/methodology">Methodology</Link>
            <Link to="/login">Sign in</Link>
            <Link to="/register">Create account</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
