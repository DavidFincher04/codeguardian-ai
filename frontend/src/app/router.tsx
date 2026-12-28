import type { ReactNode } from "react";
import { Route, Routes } from "react-router-dom";

import { LoginPage } from "../features/auth/LoginPage";
import { RegisterPage } from "../features/auth/RegisterPage";
import { DashboardPage } from "../features/dashboard/DashboardPage";
import { GraphExplorerPage } from "../features/graph/GraphExplorerPage";
import { LandingPage } from "../features/landing/LandingPage";
import { MethodologyPage } from "../features/methodology/MethodologyPage";
import { NewScanPage } from "../features/scan-intake/NewScanPage";
import { ScanWorkspacePage } from "../features/workspace/ScanWorkspacePage";

/**
 * Route table from docs/workstreams.md §2.3 (W0 placeholder; owner W8).
 * `/app/**` will require a logged-in user once W8 wires `/auth/me`.
 */
function RequireAuthPlaceholder({ children }: { children: ReactNode }) {
  return <>{children}</>;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        path="/app"
        element={
          <RequireAuthPlaceholder>
            <DashboardPage />
          </RequireAuthPlaceholder>
        }
      />
      <Route
        path="/app/scan/new"
        element={
          <RequireAuthPlaceholder>
            <NewScanPage />
          </RequireAuthPlaceholder>
        }
      />
      <Route
        path="/app/scans/:id"
        element={
          <RequireAuthPlaceholder>
            <ScanWorkspacePage />
          </RequireAuthPlaceholder>
        }
      />
      <Route
        path="/app/scans/:id/graph"
        element={
          <RequireAuthPlaceholder>
            <GraphExplorerPage />
          </RequireAuthPlaceholder>
        }
      />
      <Route path="/methodology" element={<MethodologyPage />} />
    </Routes>
  );
}
