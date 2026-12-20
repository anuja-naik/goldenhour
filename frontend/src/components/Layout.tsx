import { useState, type FormEvent } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../api/client";
import { useAuth } from "../auth";
import { useAsync } from "../hooks/useAsync";
import type { Role } from "../api/types";
import { ErrorBox, Modal, Notice } from "./ui";

const NAV: { to: string; label: string; roles: Role[] }[] = [
  { to: "/coverage", label: "Coverage map", roles: ["admin", "dispatcher", "planner"] },
  { to: "/gaps", label: "Golden-hour gaps", roles: ["admin", "dispatcher", "planner"] },
  { to: "/dispatch", label: "Dispatch", roles: ["admin", "dispatcher"] },
  { to: "/hospitals", label: "Hospitals", roles: ["admin", "dispatcher", "planner"] },
  { to: "/settings", label: "Settings & runs", roles: ["admin", "dispatcher", "planner"] },
  { to: "/users", label: "Users", roles: ["admin"] },
];

const ROLE_LABEL: Record<Role, string> = { admin: "Admin", dispatcher: "Dispatcher", planner: "Planner" };

export function Layout() {
  const { user, logout, can } = useAuth();
  const [menuOpen, setMenuOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const net = useAsync(() => api.network(), []);

  return (
    <div className="shell">
      <header className="topbar">
        <button className="icon-btn menu-btn" aria-label="Open menu" onClick={() => setMenuOpen((o) => !o)}>☰</button>
        <div className="brand">
          <span className="brand-mark" aria-hidden>+</span>
          <span>GoldenHour</span>
        </div>
        <div className="topbar-user">
          <span className="user-name">{user?.full_name}</span>
          <span className="badge badge-muted">{user && ROLE_LABEL[user.role]}</span>
          <button className="btn btn-ghost btn-small" onClick={() => setPwOpen(true)}>Password</button>
          <button className="btn btn-ghost btn-small" onClick={logout}>Sign out</button>
        </div>
      </header>
      <nav className={`sidebar ${menuOpen ? "open" : ""}`} onClick={() => setMenuOpen(false)}>
        {NAV.filter((n) => can(...n.roles)).map((n) => (
          <NavLink key={n.to} to={n.to} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>{n.label}</NavLink>
        ))}
        <div className="sidebar-foot muted">
          Decision support only. Capability levels are simplified and are not medical advice.
        </div>
      </nav>
      <main className="content">
        {net.data?.is_demo && (
          <Notice kind="warn">
            <b>Demo data.</b> The roads, towns and hospitals shown are fictional (placed offshore on purpose). Import real
            OpenStreetMap and hospital data to use GoldenHour for a real state.
          </Notice>
        )}
        {net.data && !net.data.ready && <Notice kind="warn">Routing is not ready: {net.data.message}</Notice>}
        <Outlet />
      </main>
      {pwOpen && <PasswordModal onClose={() => setPwOpen(false)} />}
    </div>
  );
}

function PasswordModal({ onClose }: { onClose: () => void }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (next.length < 8) return setError("New password must be at least 8 characters");
    if (next !== confirm) return setError("New passwords do not match");
    setBusy(true);
    try {
      await api.changePassword(current, next);
      setDone(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Change password" onClose={onClose}>
      {done ? (
        <><Notice kind="success">Password changed.</Notice><button className="btn" onClick={onClose}>Close</button></>
      ) : (
        <form onSubmit={submit} className="form">
          <label>Current password<input type="password" value={current} onChange={(e) => setCurrent(e.target.value)} required autoComplete="current-password" /></label>
          <label>New password<input type="password" value={next} onChange={(e) => setNext(e.target.value)} required minLength={8} autoComplete="new-password" /></label>
          <label>Confirm new password<input type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} required autoComplete="new-password" /></label>
          {error && <ErrorBox message={error} />}
          <div className="form-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Change password"}</button>
          </div>
        </form>
      )}
    </Modal>
  );
}
