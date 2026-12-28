import { Navigate, Outlet, useLocation } from "react-router-dom";

import { Spinner } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { buildLoginUrl } from "@/lib/navigation";

/**
 * Guards `/app/**`: waits for the session check, then redirects anonymous
 * visitors to `/login?next=<path+search+hash>` so they return after signing in.
 */
export function ProtectedRoute() {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return (
      <div className="cg-route-loading">
        <Spinner size="lg" label="Checking your session" />
        <p>Checking your session…</p>
      </div>
    );
  }

  if (!user) {
    const target = buildLoginUrl(
      location.pathname,
      location.search,
      location.hash,
    );
    return <Navigate to={target} replace />;
  }

  return <Outlet />;
}
