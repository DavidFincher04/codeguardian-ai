import { Route, Routes } from "react-router-dom";

import { AppShell, PublicLayout } from "@/components/layout";
import { LoginPage } from "@/features/auth/LoginPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { GraphExplorerPage } from "@/features/graph/GraphExplorerPage";
import { LandingPage } from "@/features/landing/LandingPage";
import { MethodologyPage } from "@/features/methodology/MethodologyPage";
import { NewScanPage } from "@/features/scan-intake/NewScanPage";
import { ScanWorkspacePage } from "@/features/workspace/ScanWorkspacePage";

import { GuestOnlyRoute } from "./GuestOnlyRoute";
import { NotFound } from "./NotFound";
import { ProtectedRoute } from "./ProtectedRoute";

/**
 * Route table from docs/contracts/frontend.md (owner W8).
 *
 * Public routes (`/`, `/login`, `/register`, `/methodology`) share a minimal
 * header/footer. Auth pages are guest-only. `/app/**` requires a session and
 * renders inside the app shell.
 */
export function AppRoutes() {
  return (
    <Routes>
      <Route element={<PublicLayout />}>
        <Route path="/" element={<LandingPage />} />
        <Route
          path="/login"
          element={
            <GuestOnlyRoute>
              <LoginPage />
            </GuestOnlyRoute>
          }
        />
        <Route
          path="/register"
          element={
            <GuestOnlyRoute>
              <RegisterPage />
            </GuestOnlyRoute>
          }
        />
        <Route path="/methodology" element={<MethodologyPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/app" element={<DashboardPage />} />
          <Route path="/app/scan/new" element={<NewScanPage />} />
          <Route path="/app/scans/:id" element={<ScanWorkspacePage />} />
          <Route path="/app/scans/:id/graph" element={<GraphExplorerPage />} />
        </Route>
      </Route>
    </Routes>
  );
}
