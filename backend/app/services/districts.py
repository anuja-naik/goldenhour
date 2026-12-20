"""District boundaries (optional GeoJSON) and point-in-polygon lookup."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.strtree import STRtree
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import District

_lock = threading.Lock()
_index: tuple[STRtree, list, list[str]] | None = None


def invalidate() -> None:
    global _index
    with _lock:
        _index = None


def load_geojson(db: Session, path: str | Path, name_field: str = "district") -> int:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    feats = data.get("features") if data.get("type") == "FeatureCollection" else [data]
    rows = []
    for f in feats or []:
        props = f.get("properties") or {}
        name = props.get(name_field) or props.get("name") or props.get("NAME")
        geom = f.get("geometry")
        if not name or not geom or geom.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        shape(geom)  # validates the geometry; raises on malformed coordinates
        rows.append(District(name=str(name).strip(), geometry=geom))
    if not rows:
        raise ValueError(f"No Polygon/MultiPolygon features with a '{name_field}' or 'name' property found")
    db.execute(delete(District))
    db.add_all(rows)
    db.commit()
    invalidate()
    return len(rows)


def _get_index(db: Session):
    global _index
    with _lock:
        if _index is None:
            ds = db.scalars(select(District)).all()
            geoms = [shape(d.geometry) for d in ds]
            _index = (STRtree(geoms), geoms, [d.name for d in ds]) if geoms else (None, [], [])
        return _index


def district_for(db: Session, lat: float, lon: float) -> str | None:
    tree, geoms, names = _get_index(db)
    if tree is None:
        return None
    p = Point(lon, lat)
    for i in tree.query(p):
        if geoms[int(i)].covers(p):
            return names[int(i)]
    return None


def districts_for(db: Session, pts: list[tuple[float, float]]) -> list[str | None]:
    return [district_for(db, lat, lon) for lat, lon in pts]
