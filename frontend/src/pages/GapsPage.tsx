import { useMemo, useState } from "react";
import { CircleMarker, Polyline, Tooltip } from "react-leaflet";
import { ApiError, api } from "../api/client";
import { boundsOf, FitBounds, MapBase } from "../components/MapBase";
import { ErrorBox, Notice, PageHeader, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { fmtKm, fmtMin } from "../format";

export function GapsPage() {
  const [limit, setLimit] = useState(20);
  const gaps = useAsync(async () => {
    try {
      return await api.gaps(limit);
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) return null;
      throw e;
    }
  }, [limit]);
  const [selected, setSelected] = useState<number | null>(null);

  const list = gaps.data?.gaps ?? [];
  const sel = list.find((g) => g.rank === selected) ?? null;
  const bounds = useMemo(
    () => (sel ? boundsOf(sel.coords as [number, number][]) : boundsOf(list.flatMap((g) => g.coords as [number, number][]))),
    [sel, list],
  );

  if (gaps.loading && !gaps.data) return <Spinner />;
  if (gaps.error) return <ErrorBox message={gaps.error} onRetry={gaps.reload} />;
  if (gaps.data === null) return <><PageHeader title="Golden-hour gaps" /><Notice>No coverage run yet.</Notice></>;

  return (
    <>
      <PageHeader
        title="Golden-hour gaps"
        subtitle="Continuous highway stretches where the nearest trauma care is more than the golden-hour threshold away, worst first."
        actions={
          <label className="inline-field">Show
            <select value={limit} onChange={(e) => setLimit(+e.target.value)}>
              {[10, 20, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
        }
      />
      {list.length === 0 ? <Notice kind="success">No golden-hour gaps: every highway segment is within the threshold.</Notice> : (
        <div className="split">
          <div className="map-card">
            <MapBase className="map-tall">
              <FitBounds bounds={bounds} />
              {list.map((g) => (
                <Polyline key={g.rank} positions={g.coords as [number, number][]} eventHandlers={{ click: () => setSelected(g.rank) }}
                  pathOptions={{ color: g.rank === selected ? "#111827" : "#c62828", weight: g.rank === selected ? 9 : 6, opacity: 0.9 }}>
                  <Tooltip sticky>#{g.rank} {g.road} · {fmtKm(g.length_km)} · worst {g.unreachable ? "no route" : fmtMin(g.worst_minutes)}</Tooltip>
                </Polyline>
              ))}
              {sel && <CircleMarker center={sel.worst_point} radius={9} pathOptions={{ color: "#111827", fillColor: "#fde047", fillOpacity: 1 }}>
                <Tooltip permanent direction="top">Worst point: {fmtMin(sel.worst_minutes)}</Tooltip>
              </CircleMarker>}
            </MapBase>
          </div>
          <aside className="side-card">
            <div className="table-scroll">
              <table className="table table-click">
                <thead><tr><th>#</th><th>Highway</th><th>District</th><th className="num">Length</th><th className="num">Worst time</th></tr></thead>
                <tbody>
                  {list.map((g) => (
                    <tr key={g.rank} className={g.rank === selected ? "selected" : ""} onClick={() => setSelected(g.rank === selected ? null : g.rank)}>
                      <td>{g.rank}</td>
                      <td><b>{g.road}</b>{g.road_name && g.road_name !== g.road ? <div className="muted small">{g.road_name}</div> : null}</td>
                      <td>{g.districts.join(", ") || "—"}</td>
                      <td className="num">{fmtKm(g.length_km)}</td>
                      <td className="num text-error">{g.unreachable ? "No route" : fmtMin(g.worst_minutes)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {sel && (
              <div className="detail">
                <h3>#{sel.rank} {sel.road}</h3>
                <p>{fmtKm(sel.length_km)} beyond the golden hour. At the worst point a crash victim is{" "}
                  <b>{sel.unreachable ? "not reachable by road" : fmtMin(sel.worst_minutes)}</b> from the nearest qualifying hospital
                  {sel.nearest_hospital ? <> ({sel.nearest_hospital})</> : null}.</p>
                <p className="muted small">Use the what-if planner on the coverage map to test a new trauma centre near this stretch.</p>
              </div>
            )}
          </aside>
        </div>
      )}
    </>
  );
}
