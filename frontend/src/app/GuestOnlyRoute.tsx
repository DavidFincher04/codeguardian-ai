import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { Spinner } from "@/components/ui";
import { useAuth } from "@/features/auth/AuthProvider";
import { getNextFromSearch } from "@/lib/navigation";

/**
 * Keeps authenticated users away from `/login` and `/register`, sending them
 * to a validated internal `next` path (or `/app`). No open redirects.
 */
export function GuestOnlyRoute({ children }: { children: ReactNode }) {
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

  if (user) {
    return <Navigate to={getNextFromSearch(location.search)} replace />;
  }

  return <>{children}</>;
}
