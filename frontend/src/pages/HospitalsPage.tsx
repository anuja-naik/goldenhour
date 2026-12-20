import { useMemo, useRef, useState, type FormEvent } from "react";
import { Marker } from "react-leaflet";
import { api } from "../api/client";
import type { Confidence, Designation, Hospital, HospitalInput } from "../api/types";
import { useAuth } from "../auth";
import { ClickHandler, ICONS, MapBase } from "../components/MapBase";
import { ConfidenceBadge, DesignationBadge, ErrorBox, LevelBadge, Modal, Notice, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { fmtDate } from "../format";

const PAGE = 25;
const CAPS: { key: keyof HospitalInput; label: string }[] = [
  { key: "emergency_24x7", label: "24x7 emergency" },
  { key: "has_ct", label: "CT scan" },
  { key: "has_xray", label: "X-ray" },
  { key: "general_surgery", label: "General surgery" },
  { key: "neurosurgery", label: "Neurosurgery" },
  { key: "orthopaedics", label: "Orthopaedics" },
];

const EMPTY: HospitalInput = {
  name: "", address: null, district: null, phone: null, lat: NaN, lon: NaN, emergency_24x7: true, has_ct: false,
  has_xray: false, general_surgery: false, neurosurgery: false, orthopaedics: false, scheme_designated: "unknown",
  data_confidence: "unverified", source: null, notes: null, is_active: true,
};

export function HospitalsPage() {
  const { can } = useAuth();
  const isAdmin = can("admin");
  const [q, setQ] = useState("");
  const [district, setDistrict] = useState("");
  const [level, setLevel] = useState("");
  const [confidence, setConfidence] = useState("");
  const [designated, setDesignated] = useState("");
  const [page, setPage] = useState(0);
  const [editing, setEditing] = useState<Hospital | "new" | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const list = useAsync(() => api.hospitals({ q, district, level, confidence, designated, limit: PAGE, offset: page * PAGE, include_inactive: isAdmin ? "true" : undefined }),
    [q, district, level, confidence, designated, page, isAdmin]);
  const districts = useAsync(() => api.districts(), []);
  const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / PAGE));

  function filter<T>(setter: (v: T) => void) {
    return (v: T) => { setter(v); setPage(0); };
  }

  async function remove(h: Hospital) {
    if (!window.confirm(`Delete ${h.name}? This cannot be undone. To keep history, edit it and untick "Active" instead.`)) return;
    setActionError(null);
    try {
      await api.deleteHospital(h.id);
      void list.reload();
    } catch (e) {
      setActionError((e as Error).message);
    }
  }

  async function download(path: string, name: string) {
    setActionError(null);
    try { await api.download(path, name); } catch (e) { setActionError((e as Error).message); }
  }

  return (
    <>
      <PageHeader
        title="Hospitals"
        subtitle="Capability levels are derived from the facilities ticked. Confidence shows how well each record has been checked."
        actions={<>
          <button className="btn btn-ghost" onClick={() => download("/api/hospitals/export.csv", "hospitals.csv")}>Export CSV</button>
          {isAdmin && <button className="btn" onClick={() => setImportOpen(true)}>Import CSV</button>}
          {isAdmin && <button className="btn btn-primary" onClick={() => setEditing("new")}>Add hospital</button>}
        </>}
      />
      <div className="filters">
        <input placeholder="Search name or address" value={q} onChange={(e) => filter(setQ)(e.target.value)} aria-label="Search" />
        <select value={district} onChange={(e) => filter(setDistrict)(e.target.value)} aria-label="District">
          <option value="">All districts</option>
          {districts.data?.map((d) => <option key={d}>{d}</option>)}
        </select>
        <select value={level} onChange={(e) => filter(setLevel)(e.target.value)} aria-label="Level">
          <option value="">All levels</option><option value="L1">L1 Trauma</option><option value="L2">L2 Emergency</option>
          <option value="L3">L3 Stabilise</option><option value="none">No emergency</option>
        </select>
        <select value={designated} onChange={(e) => filter(setDesignated)(e.target.value)} aria-label="Scheme">
          <option value="">Any scheme status</option><option value="yes">Scheme: yes</option><option value="no">Scheme: no</option><option value="unknown">Scheme: unknown</option>
        </select>
        <select value={confidence} onChange={(e) => filter(setConfidence)(e.target.value)} aria-label="Confidence">
          <option value="">Any confidence</option><option value="verified">Verified</option><option value="unverified">Unverified</option><option value="low">Low</option>
        </select>
      </div>
      {actionError && <ErrorBox message={actionError} />}
      {list.error && <ErrorBox message={list.error} onRetry={list.reload} />}
      {list.loading && !list.data ? <Spinner /> : (
        <div className="card">
          <div className="table-scroll">
            <table className="table">
              <thead><tr><th>Name</th><th>Level</th><th>District</th><th>Scheme</th><th>Confidence</th><th>Updated</th>{isAdmin && <th />}</tr></thead>
              <tbody>
                {list.data?.items.map((h) => (
                  <tr key={h.id} className={h.is_active ? "" : "inactive"}>
                    <td><b>{h.name}</b>{!h.is_active && <span className="badge badge-muted">inactive</span>}{h.phone && <div className="muted small">{h.phone}</div>}</td>
                    <td><LevelBadge level={h.level} /></td>
                    <td>{h.district ?? "—"}</td>
                    <td><DesignationBadge value={h.scheme_designated} /></td>
                    <td><ConfidenceBadge value={h.data_confidence} /></td>
                    <td className="small">{fmtDate(h.updated_at)}</td>
                    {isAdmin && <td className="row-actions">
                      <button className="btn btn-small" onClick={() => setEditing(h)}>Edit</button>
                      <button className="btn btn-small btn-danger" onClick={() => remove(h)}>Delete</button>
                    </td>}
                  </tr>
                ))}
                {list.data?.items.length === 0 && <tr><td colSpan={7} className="muted">No hospitals match these filters.</td></tr>}
              </tbody>
            </table>
          </div>
          <div className="pager">
            <span className="muted">{list.data?.total ?? 0} hospitals</span>
            <button className="btn btn-small" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
            <span>Page {page + 1} of {pages}</span>
            <button className="btn btn-small" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </div>
      )}
      {editing && <HospitalForm initial={editing === "new" ? null : editing} districts={districts.data ?? []}
        onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void list.reload(); }} />}
      {importOpen && <ImportModal onClose={() => setImportOpen(false)} onDone={() => list.reload()} />}
    </>
  );
}

function HospitalForm({ initial, districts, onClose, onSaved }: {
  initial: Hospital | null; districts: string[]; onClose: () => void; onSaved: () => void;
}) {
  const [f, setF] = useState<HospitalInput>(() => initial ? { ...initial } : { ...EMPTY });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = <K extends keyof HospitalInput>(k: K, v: HospitalInput[K]) => setF((o) => ({ ...o, [k]: v }));
  const hasPoint = Number.isFinite(f.lat) && Number.isFinite(f.lon);
  const center = useMemo<[number, number]>(() => hasPoint ? [f.lat, f.lon] : [19.0, 75.5],
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!hasPoint) return setError("Set the location: click the map or type latitude and longitude.");
    setBusy(true);
    setError(null);
    const body: HospitalInput = { ...f, address: f.address || null, district: f.district || null, phone: f.phone || null,
      source: f.source || null, notes: f.notes || null };
    try {
      if (initial) await api.updateHospital(initial.id, body); else await api.createHospital(body);
      onSaved();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const num = (v: string) => (v.trim() === "" ? NaN : Number(v));

  return (
    <Modal title={initial ? `Edit ${initial.name}` : "Add hospital"} onClose={onClose} wide>
      <form className="form" onSubmit={submit}>
        <div className="row">
          <label className="grow">Name<input value={f.name} onChange={(e) => set("name", e.target.value)} required maxLength={255} /></label>
          <label>Phone<input value={f.phone ?? ""} onChange={(e) => set("phone", e.target.value)} maxLength={50} /></label>
        </div>
        <label>Address<input value={f.address ?? ""} onChange={(e) => set("address", e.target.value)} /></label>
        <div className="row">
          <label>Latitude<input value={Number.isFinite(f.lat) ? f.lat : ""} onChange={(e) => set("lat", num(e.target.value))} inputMode="decimal" /></label>
          <label>Longitude<input value={Number.isFinite(f.lon) ? f.lon : ""} onChange={(e) => set("lon", num(e.target.value))} inputMode="decimal" /></label>
          <label>District
            <input list="district-list" value={f.district ?? ""} onChange={(e) => set("district", e.target.value)} placeholder="Auto from boundaries" />
            <datalist id="district-list">{districts.map((d) => <option key={d} value={d} />)}</datalist>
          </label>
        </div>
        <div className="mini-map">
          <MapBase center={center} zoom={hasPoint ? 11 : 6} crosshair>
            <ClickHandler onClick={(la, lo) => setF((o) => ({ ...o, lat: la, lon: lo }))} />
            {hasPoint && <Marker position={[f.lat, f.lon]} icon={ICONS.site} />}
          </MapBase>
          <span className="muted small">Click the map to set the location.</span>
        </div>
        <fieldset className="caps">
          <legend>Facilities</legend>
          {CAPS.map((c) => (
            <label key={c.key} className="check"><input type="checkbox" checked={f[c.key] as boolean} onChange={(e) => set(c.key, e.target.checked as never)} />{c.label}</label>
          ))}
        </fieldset>
        <div className="row">
          <label>Cashless scheme designated
            <select value={f.scheme_designated} onChange={(e) => set("scheme_designated", e.target.value as Designation)}>
              <option value="yes">Yes</option><option value="no">No</option><option value="unknown">Unknown</option>
            </select>
          </label>
          <label>Data confidence
            <select value={f.data_confidence} onChange={(e) => set("data_confidence", e.target.value as Confidence)}>
              <option value="verified">Verified (checked by phone or visit)</option><option value="unverified">Unverified</option><option value="low">Low</option>
            </select>
          </label>
          <label className="check check-inline"><input type="checkbox" checked={f.is_active} onChange={(e) => set("is_active", e.target.checked)} />Active</label>
        </div>
        <div className="row">
          <label className="grow">Source<input value={f.source ?? ""} onChange={(e) => set("source", e.target.value)} placeholder="e.g. State health department list" /></label>
        </div>
        <label>Notes<textarea value={f.notes ?? ""} onChange={(e) => set("notes", e.target.value)} rows={2} /></label>
        {error && <ErrorBox message={error} />}
        <div className="form-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save hospital"}</button>
        </div>
      </form>
    </Modal>
  );
}

function ImportModal({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [res, setRes] = useState<{ created: number; updated: number; errors: { line: number; error: string }[] } | null>(null);

  async function upload(e: FormEvent) {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return setError("Choose a CSV file first.");
    setBusy(true);
    setError(null);
    try {
      setRes(await api.importHospitals(file));
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Import hospitals from CSV" onClose={onClose}>
      <p className="muted">
        Rows with an <code>id</code> update that hospital; rows matching an existing name within 150 m update it; other rows are added.
        Capability columns take yes/no.
      </p>
      <button className="link-btn" onClick={() => api.download("/api/hospitals/template.csv", "hospitals_template.csv").catch((e) => setError(e.message))}>
        Download the CSV template
      </button>
      <form className="form" onSubmit={upload}>
        <input type="file" accept=".csv,text/csv" ref={fileRef} aria-label="CSV file" />
        {error && <ErrorBox message={error} />}
        {res && (
          <Notice kind={res.errors.length ? "warn" : "success"}>
            {res.created} added, {res.updated} updated{res.errors.length ? `, ${res.errors.length} rows skipped:` : "."}
            {res.errors.length > 0 && <ul className="small">{res.errors.slice(0, 20).map((e) => <li key={e.line}>Line {e.line}: {e.error}</li>)}</ul>}
          </Notice>
        )}
        <div className="form-actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>Close</button>
          <button className="btn btn-primary" disabled={busy}>{busy ? "Importing…" : "Upload"}</button>
        </div>
      </form>
    </Modal>
  );
}
