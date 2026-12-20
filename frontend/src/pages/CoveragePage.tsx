import { useMemo, useState } from "react";
import L from "leaflet";
import { GeoJSON, Marker, Polyline, Popup } from "react-leaflet";
import { ApiError, api } from "../api/client";
import type { Band, Bucket, Hospital, SegmentCollection, SegmentProps, WhatIfResult } from "../api/types";
import { useAuth } from "../auth";
import { ClickHandler, FitBounds, ICONS, MapBase } from "../components/MapBase";
import { RunCoverageButton } from "../components/RunCoverageButton";
import { BandBar, ErrorBox, LevelBadge, Notice, PageHeader, Spinner, Stat } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { BAND_COLOR, escapeHtml, fmtDate, fmtKm, fmtMin, fmtPct } from "../format";

const BANDS: Band[] = ["green", "amber", "red", "unreachable"];

export function CoveragePage() {
  const { can } = useAuth();
  const latest = useAsync(async () => {
    try {
      return await api.latestRun();
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }, []);
  const run = latest.data;
  const segs = useAsync(() => (run ? api.segments(run.id) : Promise.resolve(null)), [run?.id]);
  // Draw only hospitals tagged with an emergency level; the register still lists all facilities.
  const hospitals = useAsync(async () => {
    const pages = await Promise.all((["L1", "L2", "L3"] as const).map((level) => api.hospitals({ level, limit: 5000 })));
    const items = pages.flatMap((page) => page.items);
    return { items, total: items.length };
  }, []);

  const [show, setShow] = useState<Record<Band, boolean>>({ green: true, amber: true, red: true, unreachable: true });
  const [showHosp, setShowHosp] = useState(true);
  const [tab, setTab] = useState<"district" | "road">("district");
  const [planning, setPlanning] = useState(false);
  const [sites, setSites] = useState<{ lat: number; lon: number }[]>([]);
  const [whatIf, setWhatIf] = useState<WhatIfResult | null>(null);
  const [wiBusy, setWiBusy] = useState(false);
  const [wiError, setWiError] = useState<string | null>(null);

  const bounds = useMemo(() => {
    const f = segs.data?.features;
    if (!f?.length) return null;
    const b = L.latLngBounds([]);
    f.forEach((x) => x.geometry.coordinates.forEach(([lon, lat]) => b.extend([lat, lon])));
    return b;
  }, [segs.data]);

  const filtered: SegmentCollection | null = useMemo(() => {
    if (!segs.data) return null;
    return { ...segs.data, features: segs.data.features.filter((f) => show[f.properties.band]) };
  }, [segs.data, show]);

  async function runWhatIf() {
    setWiBusy(true);
    setWiError(null);
    try {
      setWhatIf(await api.whatIf(sites.map((s, i) => ({ ...s, name: `Site ${i + 1}` }))));
    } catch (e) {
      setWiError((e as Error).message);
    } finally {
      setWiBusy(false);
    }
  }

  function resetPlanning() {
    setSites([]);
    setWhatIf(null);
    setWiError(null);
  }

  if (latest.loading) return <Spinner />;
  if (latest.error) return <ErrorBox message={latest.error} onRetry={latest.reload} />;

  if (!run) {
    return (
      <>
        <PageHeader title="Golden-hour coverage" />
        <Notice>No coverage run has been computed yet.</Notice>
        {can("admin") ? <RunCoverageButton onDone={latest.reload} /> : <p className="muted">Ask an admin to run coverage.</p>}
      </>
    );
  }

  const s = run.summary!;
  const o = s.overall;
  const p = s.params;
  const gapKm = o.red_km + o.unreachable_km;

  return (
    <>
      <PageHeader
        title="Golden-hour coverage"
        subtitle={<>Run {run.id} · {fmtDate(run.finished_at)} · trauma level {p.coverage_level}{p.coverage_requires_designation ? ", scheme-designated only" : ""} · speed factor ×{p.speed_factor}</>}
        actions={can("admin") && <RunCoverageButton onDone={latest.reload} label="Recompute" />}
      />
      <div className="stats">
        <Stat label={`Highway within ${p.golden_hour_min} min of trauma care`} value={fmtPct(o.coverage_pct)} hint={`${fmtKm(o.green_km + o.amber_km)} of ${fmtKm(o.total_km)}`} tone={o.coverage_pct >= 80 ? "good" : "bad"} />
        <Stat label="Golden-hour gaps" value={fmtKm(gapKm)} hint={`${fmtPct(o.gap_pct)} of highway beyond ${p.golden_hour_min} min`} tone={gapKm > 0 ? "bad" : "good"} />
        <Stat label="Median time to trauma care" value={fmtMin(s.median_minutes)} hint={`Worst: ${fmtMin(s.max_minutes)}`} />
        <Stat label="Qualifying hospitals" value={s.qualifying_hospitals} hint={`Level ${p.coverage_level} or higher`} />
      </div>

      <div className="split">
        <div className="map-card">
          <div className="map-toolbar">
            {BANDS.map((b) => (
              <label key={b} className="chip-toggle">
                <input type="checkbox" checked={show[b]} onChange={(e) => setShow({ ...show, [b]: e.target.checked })} />
                <span className="swatch" style={{ background: BAND_COLOR[b] }} />
                {b === "green" ? `≤ ${p.green_max_min} min` : b === "amber" ? `${p.green_max_min}–${p.golden_hour_min} min` : b === "red" ? `> ${p.golden_hour_min} min` : "No route"}
              </label>
            ))}
            <label className="chip-toggle">
              <input type="checkbox" checked={showHosp} onChange={(e) => setShowHosp(e.target.checked)} /> Hospitals
            </label>
            {can("admin", "planner") && (
              <button className={`btn btn-small ${planning ? "btn-primary" : ""}`} onClick={() => { setPlanning(!planning); resetPlanning(); }}>
                {planning ? "Exit planner" : "What-if planner"}
              </button>
            )}
          </div>
          {segs.loading && <Spinner label="Loading highway segments…" />}
          {segs.error && <ErrorBox message={segs.error} onRetry={segs.reload} />}
          <MapBase className="map-tall" crosshair={planning}>
            <FitBounds bounds={bounds} />
            {filtered && (
              <GeoJSON
                key={`${run.id}-${BANDS.map((b) => +show[b]).join("")}-${planning}`}
                interactive={!planning}
                data={filtered as unknown as GeoJSON.FeatureCollection}
                style={(f) => ({ color: BAND_COLOR[(f?.properties as SegmentProps).band], weight: 5, opacity: 0.9 })}
                onEachFeature={(f, layer) => {
                  const pr = f.properties as SegmentProps;
                  layer.bindPopup(
                    `<b>${escapeHtml(pr.road)}</b>${pr.road_name ? ` · ${escapeHtml(pr.road_name)}` : ""}<br/>` +
                    `${escapeHtml(pr.district ?? "No district")}<br/>` +
                    `Time to trauma care: <b>${fmtMin(pr.minutes)}</b><br/>` +
                    `Nearest qualifying: ${escapeHtml(pr.hospital ?? "none reachable")}`);
                }}
              />
            )}
            {showHosp && hospitals.data?.items.map((h) => <HospitalMarker key={h.id} h={h} />)}
            {planning && <ClickHandler onClick={(lat, lon) => setSites((cur) => (cur.length < 5 ? [...cur, { lat, lon }] : cur))} />}
            {sites.map((st, i) => (
              <Marker key={i} position={[st.lat, st.lon]} icon={ICONS.site}><Popup>Proposed site {i + 1}</Popup></Marker>
            ))}
            {whatIf?.improved_segments.map((sg) => (
              <Polyline key={sg.segment_id} positions={sg.coordinates.map(([lon, lat]) => [lat, lon] as [number, number])}
                pathOptions={{ color: "#1d4ed8", weight: 8, opacity: 0.85 }} />
            ))}
          </MapBase>
        </div>

        <aside className="side-card">
          {planning ? (
            <WhatIfPanel sites={sites} onRemove={(i) => setSites(sites.filter((_, j) => j !== i))} result={whatIf}
              busy={wiBusy} error={wiError} onRun={runWhatIf} onReset={resetPlanning} goldenHour={p.golden_hour_min} />
          ) : (
            <>
              <div className="tabs">
                <button className={tab === "district" ? "active" : ""} onClick={() => setTab("district")}>By district</button>
                <button className={tab === "road" ? "active" : ""} onClick={() => setTab("road")}>By highway</button>
              </div>
              <BucketTable rows={tab === "district" ? s.by_district : s.by_road} />
              <p className="muted small">Sorted worst first. Coverage = share of highway length within {p.golden_hour_min} min of a level {p.coverage_level}+ hospital.</p>
            </>
          )}
        </aside>
      </div>
    </>
  );
}

function BucketTable({ rows }: { rows: (Bucket & { name: string })[] }) {
  return (
    <div className="table-scroll">
      <table className="table">
        <thead><tr><th>Name</th><th className="num">Length</th><th className="num">Covered</th><th>Bands</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <td>{r.name}</td>
              <td className="num">{fmtKm(r.total_km)}</td>
              <td className={`num ${r.coverage_pct < 60 ? "text-error" : ""}`}>{fmtPct(r.coverage_pct)}</td>
              <td><BandBar green={r.green_km} amber={r.amber_km} red={r.red_km} unreachable={r.unreachable_km} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function WhatIfPanel({ sites, onRemove, result, busy, error, onRun, onReset, goldenHour }: {
  sites: { lat: number; lon: number }[]; onRemove: (i: number) => void; result: WhatIfResult | null; busy: boolean;
  error: string | null; onRun: () => void; onReset: () => void; goldenHour: number;
}) {
  return (
    <div className="whatif">
      <h3>What-if planner</h3>
      <p className="muted small">Click the map to place up to 5 proposed trauma centres (treated as level L1). Nothing is saved.</p>
      {sites.length === 0 && <Notice>Click on the map to add a site.</Notice>}
      <ol className="site-list">
        {sites.map((s, i) => (
          <li key={i}>
            Site {i + 1}: {s.lat.toFixed(4)}, {s.lon.toFixed(4)}
            <button className="link-btn" onClick={() => onRemove(i)}>remove</button>
          </li>
        ))}
      </ol>
      <div className="form-actions">
        <button className="btn btn-ghost" onClick={onReset} disabled={!sites.length}>Clear</button>
        <button className="btn btn-primary" onClick={onRun} disabled={!sites.length || busy}>{busy ? "Computing…" : "Compute impact"}</button>
      </div>
      {error && <ErrorBox message={error} />}
      {result && result.unusable_sites.length > 0 && (
        <Notice kind="warn">
          {result.unusable_sites.map((n) => n.replace("Proposed: ", "")).join(", ")}{" "}
          {result.unusable_sites.length === 1 ? "is" : "are"} too far from any road in the network and could not improve coverage.
          Place sites on or near a highway.
        </Notice>
      )}
      {result && (
        <div className="whatif-result">
          <div className="stats stats-compact">
            <Stat label="Coverage now" value={fmtPct(result.baseline_overall.coverage_pct)} />
            <Stat label="With new sites" value={fmtPct(result.proposed.overall.coverage_pct)} tone="good" />
          </div>
          <p>
            <b>{fmtKm(result.improved_km)}</b> of highway moves to a better band ({result.improved_segments.length} segments,
            shown in blue). Highway beyond {goldenHour} min drops from{" "}
            <b>{fmtKm(result.baseline_overall.red_km + result.baseline_overall.unreachable_km)}</b> to{" "}
            <b>{fmtKm(result.proposed.overall.red_km + result.proposed.overall.unreachable_km)}</b>.
          </p>
        </div>
      )}
    </div>
  );
}

function HospitalMarker({ h }: { h: Hospital }) {
  return (
    <Marker position={[h.lat, h.lon]} icon={h.level ? ICONS[h.level] : ICONS.none}>
      <Popup>
        <b>{h.name}</b><br />
        <LevelBadge level={h.level} /><br />
        {h.district ?? ""} {h.phone ? `· ${h.phone}` : ""}
      </Popup>
    </Marker>
  );
}
