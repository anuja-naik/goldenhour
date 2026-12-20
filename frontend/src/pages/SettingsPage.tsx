import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { Config, Level } from "../api/types";
import { useAuth } from "../auth";
import { RunCoverageButton } from "../components/RunCoverageButton";
import { ErrorBox, Notice, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { fmtDate, fmtKm, fmtPct } from "../format";

type Form = Omit<Config, "updated_at">;

export function SettingsPage() {
  const { can } = useAuth();
  const isAdmin = can("admin");
  const cfg = useAsync(() => api.config(), []);
  const net = useAsync(() => api.network(), []);
  const runs = useAsync(() => api.runs(), []);
  const [form, setForm] = useState<Form | null>(null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (cfg.data) {
      const { updated_at: _ignored, ...rest } = cfg.data;
      void _ignored;
      setForm(rest);
    }
  }, [cfg.data]);

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!form) return;
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      cfg.setData(await api.saveConfig(form));
      setSaved(true);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const numField = (key: keyof Form, label: string, help: string, step = "1") => (
    <label>
      {label}
      <input type="number" step={step} value={form ? String(form[key]) : ""} disabled={!isAdmin}
        onChange={(e) => form && setForm({ ...form, [key]: e.target.value === "" ? NaN : Number(e.target.value) })} required />
      <span className="help">{help}</span>
    </label>
  );

  return (
    <>
      <PageHeader title="Settings and coverage runs" />
      <div className="grid-2">
        <section className="card">
          <h2>Scoring and coverage settings</h2>
          {cfg.loading && <Spinner />}
          {cfg.error && <ErrorBox message={cfg.error} onRetry={cfg.reload} />}
          {form && (
            <form className="form" onSubmit={save}>
              {numField("speed_factor", "Speed calibration factor", "Routing times are multiplied by this. Calibrate against real drive times (typically 1.2–1.4).", "0.05")}
              {numField("golden_hour_min", "Golden-hour threshold (min)", "Beyond this, a stretch counts as a gap.")}
              {numField("green_max_min", "Green threshold (min)", "Up to this time is shown green.")}
              {numField("non_designated_penalty_min", "Penalty: not scheme-designated (min)", "Added to a hospital's dispatch score if it is not confirmed as cashless-scheme designated.")}
              {numField("low_confidence_penalty_min", "Penalty: low data confidence (min)", "Added if the hospital's capabilities are low confidence.")}
              <label>Coverage measured to
                <select value={form.coverage_level} disabled={!isAdmin} onChange={(e) => setForm({ ...form, coverage_level: e.target.value as Level })}>
                  <option value="L1">L1 trauma hospitals</option><option value="L2">L2 or better</option><option value="L3">Any emergency care</option>
                </select>
              </label>
              <label className="check">
                <input type="checkbox" checked={form.coverage_requires_designation} disabled={!isAdmin}
                  onChange={(e) => setForm({ ...form, coverage_requires_designation: e.target.checked })} />
                Only count scheme-designated hospitals in coverage
              </label>
              {error && <ErrorBox message={error} />}
              {saved && <Notice kind="success">Saved. Dispatch uses the new values now; run coverage again to update the map.</Notice>}
              {isAdmin ? <div className="form-actions"><button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save settings"}</button></div>
                : <p className="muted small">Only admins can change settings.</p>}
              <p className="muted small">Last changed {fmtDate(cfg.data?.updated_at)}</p>
            </form>
          )}
        </section>

        <section className="card">
          <h2>Road network</h2>
          {net.loading && <Spinner />}
          {net.error && <ErrorBox message={net.error} onRetry={net.reload} />}
          {net.data && (
            <dl className="dl">
              <dt>Status</dt><dd>{net.data.ready ? "Ready" : `Not ready: ${net.data.message}`}</dd>
              <dt>Routing engine</dt><dd>{net.data.engine ?? net.data.router}</dd>
              {net.data.source_file && <><dt>Imported from</dt><dd>{net.data.source_file}{net.data.is_demo ? " (fictional demo)" : ""}</dd></>}
              {net.data.built_at && <><dt>Imported at</dt><dd>{fmtDate(net.data.built_at)}</dd></>}
              {net.data.nodes !== undefined && <><dt>Junctions / links</dt><dd>{net.data.nodes.toLocaleString()} / {net.data.edges?.toLocaleString()}</dd></>}
              <dt>Highway sampled</dt><dd>{fmtKm(net.data.highway_km)} in {net.data.segments.toLocaleString()} segments</dd>
            </dl>
          )}
          <p className="muted small">Road data is imported with the command-line tool (see README): <code>python -m app.cli import-roads state.osm.pbf</code></p>

          <h2>Coverage runs</h2>
          {isAdmin && <RunCoverageButton onDone={runs.reload} />}
          {runs.error && <ErrorBox message={runs.error} onRetry={runs.reload} />}
          <div className="table-scroll">
            <table className="table">
              <thead><tr><th>Run</th><th>Status</th><th>Finished</th><th className="num">Coverage</th><th className="num">Gap km</th></tr></thead>
              <tbody>
                {runs.data?.map((r) => (
                  <tr key={r.id}>
                    <td>{r.id}</td>
                    <td>{r.status}{r.error && <div className="text-error small">{r.error}</div>}</td>
                    <td className="small">{fmtDate(r.finished_at)}</td>
                    <td className="num">{r.summary ? fmtPct(r.summary.overall.coverage_pct) : "—"}</td>
                    <td className="num">{r.summary ? fmtKm(r.summary.overall.red_km + r.summary.overall.unreachable_km) : "—"}</td>
                  </tr>
                ))}
                {runs.data?.length === 0 && <tr><td colSpan={5} className="muted">No runs yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}
