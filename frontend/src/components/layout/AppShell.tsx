import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";

import { Alert } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { ApiError } from "@/lib/api";

import { BrandMark } from "./BrandMark";

/** Authenticated app shell for `/app/**`: skip link, header nav, main landmark. */
export function AppShell() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);

  const handleLogout = async () => {
    setLogoutError(null);
    setIsLoggingOut(true);
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (error) {
      const message =
        error instanceof ApiError && error.code === "NETWORK_ERROR"
          ? "Unable to reach the server to sign out. Check your connection and try again."
          : "Sign out failed. Please try again.";
      setLogoutError(message);
    } finally {
      setIsLoggingOut(false);
    }
  };

  return (
    <div className="cg-app-shell">
      <a className="cg-skip-link" href="#main">
        Skip to main content
      </a>
      <header className="cg-app-header">
        <div className="cg-container cg-app-header__inner">
          <Link className="cg-brand" to="/app" aria-label="CodeGuardian AI dashboard">
            <BrandMark />
            <span>CodeGuardian AI</span>
          </Link>
          <nav className="cg-app-nav" aria-label="App">
            <NavLink className="cg-app-nav__link" to="/app" end>
              Dashboard
            </NavLink>
            <NavLink className="cg-app-nav__link" to="/methodology">
              Methodology
            </NavLink>
            <NavLink className="cg-app-nav__link" to="/app/scan/new">
              New scan
            </NavLink>
          </nav>
          <div className="cg-app-user">
            {user && (
              <span className="cg-app-user__email" title={user.email}>
                {user.email}
              </span>
            )}
            <button
              type="button"
              className="cg-btn cg-btn--secondary cg-btn--sm"
              onClick={handleLogout}
              disabled={isLoggingOut}
              aria-busy={isLoggingOut || undefined}
            >
              {isLoggingOut ? "Signing out…" : "Sign out"}
            </button>
          </div>
        </div>
      </header>
      <main id="main" className="cg-app-main" tabIndex={-1}>
        <div className="cg-app-main__inner">
          {logoutError && (
            <div style={{ marginBottom: "var(--space-5)" }}>
              <Alert variant="error" title="Could not sign out">
                {logoutError}
              </Alert>
            </div>
          )}
          <Outlet />
        </div>
      </main>
    </div>
  );
}
