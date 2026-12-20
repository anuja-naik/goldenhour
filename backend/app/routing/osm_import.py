"""Build a compact routable road graph and ~1 km highway segments from an OpenStreetMap file.

Works with .osm.pbf, .osm and .osm.bz2 files (for example a Geofabrik state or zone extract).
The graph keeps only junctions as nodes; the shape of the road between junctions is kept as
geometry so routes can still be drawn accurately.
"""
from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import osmium
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

# Assumed typical travel speeds (km/h) on Indian roads by OSM road class, before calibration.
DEFAULT_SPEEDS_KMH = {
    "motorway": 80, "motorway_link": 40,
    "trunk": 65, "trunk_link": 35,
    "primary": 50, "primary_link": 30,
    "secondary": 40, "secondary_link": 25,
    "tertiary": 35, "tertiary_link": 20,
    "unclassified": 25, "residential": 20, "living_street": 10, "road": 20,
}

DETAIL_CLASSES = {
    "main": {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
             "secondary", "secondary_link", "tertiary", "tertiary_link"},
}
DETAIL_CLASSES["full"] = DETAIL_CLASSES["main"] | {"unclassified", "residential", "living_street", "road"}

DEFAULT_COVERAGE_CLASSES = ("motorway", "trunk", "primary")
EARTH_R_M = 6_371_008.8


def haversine_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres; works on scalars or numpy arrays."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi = p2 - p1
    dl = np.radians(np.asarray(lon2) - np.asarray(lon1))
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_R_M * np.arcsin(np.sqrt(a))


def parse_maxspeed(value: str | None) -> float | None:
    if not value:
        return None
    v = value.strip().lower()
    try:
        if v.endswith("mph"):
            return float(v[:-3].strip()) * 1.609344
        return float(v.replace("km/h", "").replace("kmh", "").strip())
    except ValueError:
        return None


def oneway_direction(tags: dict) -> int:
    """1 = forward only, -1 = backward only, 0 = both directions."""
    ow = (tags.get("oneway") or "").lower()
    if ow in ("yes", "true", "1"):
        return 1
    if ow == "-1":
        return -1
    if ow in ("no", "false", "0"):
        return 0
    if tags.get("highway") == "motorway" or tags.get("junction") in ("roundabout", "circular"):
        return 1
    return 0


@dataclass
class _Way:
    way_id: int
    highway: str
    ref: str | None
    name: str | None
    oneway: int
    speed_kmh: float
    node_ids: list[int]
    lats: list[float]
    lons: list[float]


class _Collector(osmium.SimpleHandler):
    def __init__(self, classes: set[str]):
        super().__init__()
        self.classes = classes
        self.ways: list[_Way] = []
        self.skipped_missing_nodes = 0

    def way(self, w):
        hw = w.tags.get("highway")
        if hw not in self.classes or w.tags.get("area") == "yes":
            return
        if w.tags.get("access") in ("no", "private") or w.tags.get("motor_vehicle") in ("no", "private"):
            return
        ids, lats, lons = [], [], []
        for n in w.nodes:
            try:
                loc = n.location
                if not loc.valid():
                    raise osmium.InvalidLocationError("invalid")
                ids.append(n.ref); lats.append(loc.lat); lons.append(loc.lon)
            except osmium.InvalidLocationError:
                self.skipped_missing_nodes += 1
        if len(ids) < 2:
            return
        tags = {k: w.tags.get(k) for k in ("highway", "oneway", "junction")}
        default = DEFAULT_SPEEDS_KMH.get(hw, 20)
        ms = parse_maxspeed(w.tags.get("maxspeed"))
        speed = min(default, ms) if ms and ms > 5 else default
        self.ways.append(_Way(w.id, hw, w.tags.get("ref"), w.tags.get("name"), oneway_direction(tags),
                              float(speed), ids, lats, lons))


@dataclass
class GraphBuildResult:
    path: Path
    nodes: int
    edges: int
    main_component_nodes: int
    segments: list[dict] = field(default_factory=list)
    meta: dict = field(default_factory=dict)


def _split_segments(way: _Way, target_m: float = 1000.0) -> list[dict]:
    """Cut a way's polyline into pieces of about target_m metres."""
    lats = np.asarray(way.lats); lons = np.asarray(way.lons)
    step = haversine_m(lats[:-1], lons[:-1], lats[1:], lons[1:])
    total = float(step.sum())
    if total < 50:
        return []
    n_pieces = max(1, round(total / target_m))
    piece_len = total / n_pieces
    cum = np.concatenate([[0.0], np.cumsum(step)])

    def point_at(d: float) -> tuple[float, float]:
        i = int(np.searchsorted(cum, d, side="right") - 1)
        i = min(max(i, 0), len(step) - 1)
        f = 0.0 if step[i] == 0 else (d - cum[i]) / step[i]
        return float(lats[i] + f * (lats[i + 1] - lats[i])), float(lons[i] + f * (lons[i + 1] - lons[i]))

    out = []
    for k in range(n_pieces):
        a, b = k * piece_len, (k + 1) * piece_len
        coords = [list(point_at(a))]
        inner = np.where((cum > a) & (cum < b))[0]
        coords += [[float(lats[i]), float(lons[i])] for i in inner]
        coords.append(list(point_at(b)))
        mid = point_at((a + b) / 2)
        out.append({"way_id": way.way_id, "seq": k, "road_ref": way.ref, "road_name": way.name,
                    "road_class": way.highway, "length_km": round(piece_len / 1000, 4),
                    "mid_lat": mid[0], "mid_lon": mid[1],
                    "coords": [[round(c[0], 6), round(c[1], 6)] for c in coords]})
    return out


def _densify(lats: list[float], lons: list[float], max_step_m: float) -> tuple[list[float], list[float]]:
    """Insert points so no step along the road is longer than max_step_m (keeps snapping accurate)."""
    out_lat, out_lon = [lats[0]], [lons[0]]
    for i in range(1, len(lats)):
        d = float(haversine_m(lats[i - 1], lons[i - 1], lats[i], lons[i]))
        k = int(d // max_step_m)
        for j in range(1, k + 1):
            f = j / (k + 1)
            out_lat.append(lats[i - 1] + f * (lats[i] - lats[i - 1]))
            out_lon.append(lons[i - 1] + f * (lons[i] - lons[i - 1]))
        out_lat.append(lats[i]); out_lon.append(lons[i])
    return out_lat, out_lon


def build_graph(osm_file: str | Path, out_path: str | Path, detail: str = "main",
                coverage_classes: tuple[str, ...] = DEFAULT_COVERAGE_CLASSES,
                segment_km: float = 1.0, max_step_m: float = 200.0) -> GraphBuildResult:
    osm_file = Path(osm_file)
    if not osm_file.exists():
        raise FileNotFoundError(f"OSM file not found: {osm_file}")
    if detail not in DETAIL_CLASSES:
        raise ValueError(f"detail must be one of {sorted(DETAIL_CLASSES)}")

    col = _Collector(DETAIL_CLASSES[detail])
    col.apply_file(str(osm_file), locations=True)
    ways = col.ways
    if not ways:
        raise ValueError("No routable roads found in the OSM file")

    # Junctions = nodes used more than once, plus every way's end points.
    usage = Counter()
    for w in ways:
        usage.update(w.node_ids)
        usage[w.node_ids[0]] += 1
        usage[w.node_ids[-1]] += 1
    node_index: dict[int, int] = {}
    node_lat: list[float] = []
    node_lon: list[float] = []

    def idx(nid: int, lat: float, lon: float) -> int:
        i = node_index.get(nid)
        if i is None:
            i = len(node_lat)
            node_index[nid] = i
            node_lat.append(lat); node_lon.append(lon)
        return i

    e_u, e_v, e_time, e_len, e_piece, e_rev = [], [], [], [], [], []
    piece_offsets = [0]
    g_lat: list[float] = []
    g_lon: list[float] = []

    for w in ways:
        start = 0
        for j in range(1, len(w.node_ids)):
            if usage[w.node_ids[j]] > 1 or j == len(w.node_ids) - 1:
                plats = w.lats[start:j + 1]; plons = w.lons[start:j + 1]
                length = float(haversine_m(np.array(plats[:-1]), np.array(plons[:-1]),
                                           np.array(plats[1:]), np.array(plons[1:])).sum())
                u = idx(w.node_ids[start], plats[0], plons[0])
                v = idx(w.node_ids[j], plats[-1], plons[-1])
                if u != v:
                    piece = len(piece_offsets) - 1
                    dl, dn = _densify(plats, plons, max_step_m)
                    g_lat.extend(dl); g_lon.extend(dn)
                    piece_offsets.append(len(g_lat))
                    t = max(length / (w.speed_kmh / 3.6), 0.01)
                    if w.oneway in (0, 1):
                        e_u.append(u); e_v.append(v); e_time.append(t); e_len.append(length)
                        e_piece.append(piece); e_rev.append(False)
                    if w.oneway in (0, -1):
                        e_u.append(v); e_v.append(u); e_time.append(t); e_len.append(length)
                        e_piece.append(piece); e_rev.append(True)
                start = j

    n = len(node_lat)
    if not e_u:
        raise ValueError("Road network has no edges")
    adj = coo_matrix((np.ones(len(e_u)), (e_u, e_v)), shape=(n, n)).tocsr()
    _, labels = connected_components(adj, directed=True, connection="weak")
    biggest = np.bincount(labels).argmax()
    main = labels == biggest

    segments: list[dict] = []
    cov = set(coverage_classes)
    for w in ways:
        if w.highway in cov:
            segments.extend(_split_segments(w, segment_km * 1000))

    meta = {"source_file": osm_file.name, "built_at": datetime.now(timezone.utc).isoformat(),
            "detail": detail, "coverage_classes": list(coverage_classes), "ways": len(ways),
            "nodes": n, "edges": len(e_u), "main_component_nodes": int(main.sum()),
            "segments": len(segments), "skipped_missing_nodes": col.skipped_missing_nodes,
            "speeds_kmh": DEFAULT_SPEEDS_KMH}
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.npz")
    np.savez_compressed(
        tmp,
        node_lat=np.asarray(node_lat, dtype=np.float64), node_lon=np.asarray(node_lon, dtype=np.float64),
        node_main=main, edge_u=np.asarray(e_u, dtype=np.int32), edge_v=np.asarray(e_v, dtype=np.int32),
        edge_time=np.asarray(e_time, dtype=np.float64), edge_len=np.asarray(e_len, dtype=np.float64),
        edge_piece=np.asarray(e_piece, dtype=np.int32), edge_rev=np.asarray(e_rev, dtype=bool),
        piece_offsets=np.asarray(piece_offsets, dtype=np.int64),
        geom_lat=np.asarray(g_lat, dtype=np.float32), geom_lon=np.asarray(g_lon, dtype=np.float32),
        meta=np.array(json.dumps(meta)),
    )
    tmp.replace(out_path)  # atomic swap so a running server never reads a half-written file
    return GraphBuildResult(out_path, n, len(e_u), int(main.sum()), segments, meta)


def project_km(lat, lon, lat0: float):
    """Equirectangular projection to km, good enough for nearest-neighbour search in one state."""
    lat = np.asarray(lat, dtype=np.float64); lon = np.asarray(lon, dtype=np.float64)
    return np.column_stack([lon * 111.320 * math.cos(math.radians(lat0)), lat * 110.574])
