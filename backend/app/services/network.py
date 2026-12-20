"""Road network import and district assignment."""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import CoverageRun, Hospital, RoadSegment, ScoringConfig
from ..routing.engine import reset_router_cache
from ..routing.osm_import import DEFAULT_COVERAGE_CLASSES, build_graph
from . import districts


def get_config(db: Session) -> ScoringConfig:
    cfg = db.get(ScoringConfig, 1)
    if cfg is None:
        cfg = ScoringConfig(id=1)
        db.add(cfg)
        db.commit()
    return cfg


def import_roads(db: Session, osm_file: str | Path, detail: str = "main",
                 coverage_classes: tuple[str, ...] = DEFAULT_COVERAGE_CLASSES, segment_km: float = 1.0) -> dict:
    """Build the routing graph and replace all highway segments. Old coverage runs are deleted
    because they refer to the old segments."""
    s = get_settings()
    result = build_graph(osm_file, s.graph_path, detail=detail, coverage_classes=coverage_classes,
                         segment_km=segment_km)
    db.execute(delete(CoverageRun))
    db.execute(delete(RoadSegment))
    db.commit()
    names = districts.districts_for(db, [(sg["mid_lat"], sg["mid_lon"]) for sg in result.segments])
    rows = [{**sg, "district": n} for sg, n in zip(result.segments, names)]
    for i in range(0, len(rows), 2000):
        db.execute(insert(RoadSegment), rows[i:i + 2000])
    db.commit()
    reset_router_cache()
    return result.meta


def assign_districts(db: Session) -> dict:
    """Fill in district names for segments and hospitals (run after loading district boundaries)."""
    seg_n = hosp_n = 0
    for sg in db.scalars(select(RoadSegment)):
        name = districts.district_for(db, sg.mid_lat, sg.mid_lon)
        if name != sg.district:
            sg.district = name
            seg_n += 1
    for h in db.scalars(select(Hospital).where(Hospital.district.is_(None))):
        name = districts.district_for(db, h.lat, h.lon)
        if name:
            h.district = name
            hosp_n += 1
    db.commit()
    return {"segments_updated": seg_n, "hospitals_updated": hosp_n}


def network_status(db: Session) -> dict:
    from ..routing.engine import RoutingUnavailable, get_router
    seg_count, seg_km = db.execute(select(func.count(RoadSegment.id), func.coalesce(func.sum(RoadSegment.length_km), 0))).one()
    out = {"segments": int(seg_count), "highway_km": round(float(seg_km), 1), "router": get_settings().router}
    try:
        out.update(ready=True, **get_router().info())
    except RoutingUnavailable as e:
        out.update(ready=False, message=str(e))
    src = (out.get("source_file") or "")
    out["is_demo"] = src.startswith("demo_")
    return out


__all__ = ["get_config", "import_roads", "assign_districts", "network_status"]
