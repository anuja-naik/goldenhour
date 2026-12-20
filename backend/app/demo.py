"""Generate a small FICTIONAL demo region so GoldenHour runs without real data.

The region sits in the Arabian Sea (west of Mumbai) on purpose: the roads, towns, hospitals and
districts are invented, and placing them offshore avoids any confusion with real roads or real
hospitals on the background map. The files are written in the same formats as real inputs
(OSM XML, hospital CSV, district GeoJSON), so the demo exercises the real import pipeline.
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path
from xml.sax.saxutils import quoteattr

from .services.hospitals_io import CSV_COLUMNS

TOWNS = {  # name: (lat, lon)
    "Demo City": (18.52, 70.50), "Arvali": (18.55, 70.05), "Bhimgad": (18.48, 70.95),
    "Chandpur": (18.95, 70.48), "Dongri": (19.25, 70.45), "Ekvira": (18.10, 70.52),
    "Fulgaon": (17.75, 70.55), "Ghatshil": (18.53, 69.70), "Hirapur": (18.50, 71.30),
    "Indrapuri": (18.90, 70.95), "Jamkhed": (18.15, 70.05), "Kalsubai": (19.20, 71.15),
    "Lonar": (17.85, 71.10), "Malvadi": (19.05, 69.85),
}

# (ref, name, highway class, list of towns)
ROADS = [
    ("NH-D1", "Demo National Highway 1", "trunk", ["Ghatshil", "Arvali", "Demo City", "Bhimgad", "Hirapur"]),
    ("NH-D2", "Demo National Highway 2", "trunk", ["Dongri", "Chandpur", "Demo City", "Ekvira", "Fulgaon"]),
    ("SH-D10", "Demo State Highway 10", "primary", ["Malvadi", "Chandpur", "Indrapuri", "Kalsubai"]),
    ("SH-D11", "Demo State Highway 11", "primary", ["Jamkhed", "Ekvira", "Lonar", "Hirapur"]),
    ("MDR-D20", "Demo District Road 20", "secondary", ["Arvali", "Jamkhed"]),
    ("MDR-D21", "Demo District Road 21", "secondary", ["Bhimgad", "Indrapuri"]),
    ("MDR-D22", "Demo District Road 22", "secondary", ["Arvali", "Malvadi"]),
]

# name, town, offset (dlat, dlon), capabilities, designated, confidence
HOSPITALS = [
    ("Demo City Trauma Centre", "Demo City", (0.004, 0.006),
     dict(emergency_24x7=1, has_ct=1, has_xray=1, general_surgery=1, neurosurgery=1, orthopaedics=1), "yes", "verified"),
    ("Demo City Private Hospital", "Demo City", (-0.006, -0.004),
     dict(emergency_24x7=1, has_ct=1, has_xray=1, general_surgery=1, neurosurgery=0, orthopaedics=1), "no", "verified"),
    ("Demo City Clinic", "Demo City", (0.002, -0.008), dict(emergency_24x7=1), "unknown", "unverified"),
    ("Arvali Sub-District Hospital", "Arvali", (0.003, 0.002),
     dict(emergency_24x7=1, has_xray=1, general_surgery=1), "yes", "verified"),
    ("Chandpur General Hospital", "Chandpur", (-0.003, 0.004),
     dict(emergency_24x7=1, has_ct=1, has_xray=1, general_surgery=1, orthopaedics=1), "yes", "unverified"),
    ("Dongri Primary Health Centre", "Dongri", (0.002, 0.002), dict(emergency_24x7=1), "yes", "verified"),
    ("Ekvira Rural Hospital", "Ekvira", (0.003, -0.003),
     dict(emergency_24x7=1, has_xray=1, general_surgery=1), "unknown", "low"),
    ("Fulgaon Health Centre", "Fulgaon", (0.002, 0.003), dict(emergency_24x7=1), "unknown", "unverified"),
    ("Hirapur District Hospital", "Hirapur", (-0.004, -0.002),
     dict(emergency_24x7=1, has_ct=1, has_xray=1, general_surgery=1, neurosurgery=1), "unknown", "low"),
    ("Indrapuri Nursing Home", "Indrapuri", (0.002, 0.004), dict(emergency_24x7=0, has_xray=1), "no", "unverified"),
    ("Lonar Cottage Hospital", "Lonar", (0.003, 0.001), dict(emergency_24x7=1, has_xray=1), "yes", "verified"),
    ("Bhimgad Clinic", "Bhimgad", (-0.002, 0.003), dict(emergency_24x7=1), "no", "unverified"),
]

DISTRICTS = [("Demo North", 18.75, 19.45), ("Demo Central", 18.30, 18.75), ("Demo South", 17.55, 18.30)]
LON_MIN, LON_MAX = 69.55, 71.45


def _polyline(a: tuple[float, float], b: tuple[float, float], rng: random.Random, step_km: float = 1.2):
    dist_km = math.hypot((b[0] - a[0]) * 110.6, (b[1] - a[1]) * 105.0)
    n = max(2, int(dist_km / step_km))
    amp = rng.uniform(0.01, 0.035)  # gentle curves, degrees
    waves = rng.choice([1, 2, 3])
    phase = rng.uniform(0, math.pi)
    dx, dy = b[1] - a[1], b[0] - a[0]
    norm = math.hypot(dx, dy) or 1.0
    px, py = -dy / norm, dx / norm  # perpendicular (lon, lat)
    pts = []
    for i in range(1, n):
        t = i / n
        off = amp * math.sin(math.pi * t) * math.sin(waves * math.pi * t + phase)
        pts.append((a[0] + dy * t + py * off, a[1] + dx * t + px * off))
    return pts


def write_demo_files(out_dir: Path, seed: int = 7) -> dict[str, Path]:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    next_id = [1]

    def nid() -> int:
        next_id[0] += 1
        return next_id[0]

    nodes: dict[int, tuple[float, float]] = {}
    town_node = {}
    for name, ll in TOWNS.items():
        i = nid(); nodes[i] = ll; town_node[name] = i

    ways = []
    way_id = 1000
    for ref, name, cls, towns in ROADS:
        refs = [town_node[towns[0]]]
        for a, b in zip(towns[:-1], towns[1:]):
            for p in _polyline(TOWNS[a], TOWNS[b], rng):
                i = nid(); nodes[i] = p; refs.append(i)
            refs.append(town_node[b])
        way_id += 1
        ways.append((way_id, refs, {"highway": cls, "ref": ref, "name": name}))
    # town streets (residential loops) and an isolated fragment that must not attract snapping
    for name, (lat, lon) in TOWNS.items():
        ring = [town_node[name]]
        for k in range(1, 4):
            ang = k * 2 * math.pi / 4
            i = nid(); nodes[i] = (lat + 0.01 * math.sin(ang), lon + 0.01 * math.cos(ang)); ring.append(i)
        ring.append(town_node[name])
        way_id += 1
        ways.append((way_id, ring, {"highway": "tertiary", "name": f"{name} Ring Road"}))
    frag = []
    for k in range(3):
        i = nid(); nodes[i] = (17.62, 69.62 + 0.01 * k); frag.append(i)
    way_id += 1
    ways.append((way_id, frag, {"highway": "tertiary", "name": "Isolated Demo Track"}))

    osm_path = out_dir / "demo_region.osm"
    with osm_path.open("w", encoding="utf-8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<osm version="0.6" generator="goldenhour-demo">\n')
        for i, (lat, lon) in nodes.items():
            f.write(f'  <node id="{i}" version="1" lat="{lat:.7f}" lon="{lon:.7f}"/>\n')
        for wid, refs, tags in ways:
            f.write(f'  <way id="{wid}" version="1">\n')
            for r in refs:
                f.write(f'    <nd ref="{r}"/>\n')
            for k, v in tags.items():
                f.write(f"    <tag k={quoteattr(k)} v={quoteattr(v)}/>\n")
            f.write("  </way>\n")
        f.write("</osm>\n")

    hosp_path = out_dir / "demo_hospitals.csv"
    with hosp_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for name, town, (dlat, dlon), caps, desig, conf in HOSPITALS:
            lat, lon = TOWNS[town]
            row = {c: "" for c in CSV_COLUMNS}
            row.update({"name": name, "address": f"{town} (fictional demo location)", "phone": "",
                        "lat": f"{lat + dlat:.6f}", "lon": f"{lon + dlon:.6f}",
                        "scheme_designated": desig, "data_confidence": conf,
                        "source": "GoldenHour demo data (fictional)", "notes": "Fictional hospital for demo only"})
            for k in ("emergency_24x7", "has_ct", "has_xray", "general_surgery", "neurosurgery", "orthopaedics"):
                row[k] = "yes" if caps.get(k) else "no"
            w.writerow(row)

    dist_path = out_dir / "demo_districts.geojson"
    feats = [{"type": "Feature", "properties": {"district": name},
              "geometry": {"type": "Polygon", "coordinates": [[[LON_MIN, lo], [LON_MAX, lo], [LON_MAX, hi],
                                                                [LON_MIN, hi], [LON_MIN, lo]]]}}
             for name, lo, hi in DISTRICTS]
    dist_path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    return {"osm": osm_path, "hospitals": hosp_path, "districts": dist_path}
