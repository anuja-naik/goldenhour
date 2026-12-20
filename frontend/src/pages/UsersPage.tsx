import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { Role, User } from "../api/types";
import { useAuth } from "../auth";
import { ErrorBox, Modal, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { fmtDate } from "../format";

const ROLES: { value: Role; label: string; desc: string }[] = [
  { value: "admin", label: "Admin", desc: "Manages hospitals, users, settings and coverage runs" },
  { value: "dispatcher", label: "Dispatcher", desc: "Uses the dispatch assistant; views coverage" },
  { value: "planner", label: "Planner", desc: "Views coverage and gaps; uses the what-if planner" },
];

export function UsersPage() {
  const { user: me } = useAuth();
  const users = useAsync(() => api.users(), []);
  const [creating, setCreating] = useState(false);
  const [resetFor, setResetFor] = useState<User | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function update(u: User, patch: Partial<{ role: Role; is_active: boolean }>) {
    setError(null);
    try {
      await api.updateUser(u.id, patch);
      void users.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  async function remove(u: User) {
    if (!window.confirm(`Delete ${u.email}?`)) return;
    setError(null);
    try {
      await api.deleteUser(u.id);
      void users.reload();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <>
      <PageHeader title="Users" actions={<button className="btn btn-primary" onClick={() => setCreating(true)}>Add user</button>} />
      {error && <ErrorBox message={error} />}
      {users.loading && !users.data && <Spinner />}
      {users.error && <ErrorBox message={users.error} onRetry={users.reload} />}
      {users.data && (
        <div className="card table-scroll">
          <table className="table">
            <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Created</th><th /></tr></thead>
            <tbody>
              {users.data.map((u) => (
                <tr key={u.id} className={u.is_active ? "" : "inactive"}>
                  <td>{u.full_name}{u.id === me?.id && <span className="badge badge-muted">you</span>}</td>
                  <td>{u.email}</td>
                  <td>
                    <select value={u.role} onChange={(e) => update(u, { role: e.target.value as Role })} aria-label={`Role for ${u.email}`}>
                      {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                    </select>
                  </td>
                  <td>
                    <button className="btn btn-small" onClick={() => update(u, { is_active: !u.is_active })}>
                      {u.is_active ? "Deactivate" : "Activate"}
                    </button>
                  </td>
                  <td className="small">{fmtDate(u.created_at)}</td>
                  <td className="row-actions">
                    <button className="btn btn-small" onClick={() => setResetFor(u)}>Reset password</button>
                    {u.id !== me?.id && <button className="btn btn-small btn-danger" onClick={() => remove(u)}>Delete</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ul className="muted small role-help">{ROLES.map((r) => <li key={r.value}><b>{r.label}:</b> {r.desc}</li>)}</ul>
      {creating && <CreateUser onClose={() => setCreating(false)} onDone={() => { setCreating(false); void users.reload(); }} />}
      {resetFor && <ResetPassword user={resetFor} onClose={() => setResetFor(null)} />}
    </>
  );
}

function CreateUser({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ email: "", full_name: "", role: "dispatcher" as Role, password: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createUser(f);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Add user" onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <label>Full name<input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} required /></label>
        <label>Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
        <label>Role
          <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value as Role })}>
            {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}: {r.desc}</option>)}
          </select>
        </label>
        <label>Temporary password<input type="password" value={f.password} minLength={8} onChange={(e) => setF({ ...f, password: e.target.value })} required autoComplete="new-password" />
          <span className="help">At least 8 characters. Ask the user to change it after signing in.</span></label>
        {error && <ErrorBox message={error} />}
        <div className="form-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Creating…" : "Create user"}</button>
        </div>
      </form>
    </Modal>
  );
}

function ResetPassword({ user, onClose }: { user: User; onClose: () => void }) {
  const [pw, setPw] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.updateUser(user.id, { password: pw });
      setDone(true);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <Modal title={`Reset password for ${user.email}`} onClose={onClose}>
      {done ? <><p>Password updated.</p><button className="btn" onClick={onClose}>Close</button></> : (
        <form className="form" onSubmit={submit}>
          <label>New password<input type="password" value={pw} minLength={8} onChange={(e) => setPw(e.target.value)} required autoComplete="new-password" /></label>
          {error && <ErrorBox message={error} />}
          <div className="form-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button className="btn btn-primary">Set password</button>
          </div>
        </form>
      )}
    </Modal>
  );
}
