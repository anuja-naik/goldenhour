import { StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import type { Role } from "./api/types";
import { Layout } from "./components/Layout";
import { Spinner } from "./components/ui";
import { CoveragePage } from "./pages/CoveragePage";
import { DispatchPage } from "./pages/DispatchPage";
import { GapsPage } from "./pages/GapsPage";
import { HospitalsPage } from "./pages/HospitalsPage";
import { LoginPage } from "./pages/LoginPage";
import { SettingsPage } from "./pages/SettingsPage";
import { UsersPage } from "./pages/UsersPage";
import "./styles.css";

function RequireAuth({ children, roles }: { children: ReactNode; roles?: Role[] }) {
  const { user, loading, can } = useAuth();
  const loc = useLocation();
  if (loading) return <div className="center-page"><Spinner /></div>;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (roles && !can(...roles)) {
    return <div className="content"><div className="alert alert-error">You do not have access to this page.</div></div>;
  }
  return <>{children}</>;
}

function Home() {
  const { user } = useAuth();
  return <Navigate to={user?.role === "dispatcher" ? "/dispatch" : "/coverage"} replace />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route element={<RequireAuth><Layout /></RequireAuth>}>
            <Route index element={<Home />} />
            <Route path="coverage" element={<CoveragePage />} />
            <Route path="gaps" element={<GapsPage />} />
            <Route path="dispatch" element={<RequireAuth roles={["admin", "dispatcher"]}><DispatchPage /></RequireAuth>} />
            <Route path="hospitals" element={<HospitalsPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="users" element={<RequireAuth roles={["admin"]}><UsersPage /></RequireAuth>} />
            <Route path="*" element={<Home />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </StrictMode>,
);
