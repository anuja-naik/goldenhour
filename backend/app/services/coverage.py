"""Golden-hour coverage: travel time from every highway segment to the nearest qualifying hospital."""
from __future__ import annotations

import logging
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import CoverageResult, CoverageRun, Hospital, RoadSegment, ScoringConfig
from ..routing.engine import get_router
from .levels import hospital_level, meets
from .network import get_config

log = logging.getLogger(__name__)


@dataclass
class Target:
    hospital_id: int | None
    name: str
    lat: float
    lon: float


def config_params(cfg: ScoringConfig) -> dict:
    return {"speed_factor": cfg.speed_factor, "golden_hour_min": cfg.golden_hour_min,
            "green_max_min": cfg.green_max_min, "coverage_level": cfg.coverage_level,
            "coverage_requires_designation": cfg.coverage_requires_designation}


def qualifying_targets(db: Session, params: dict) -> list[Target]:
    out = []
    for h in db.scalars(select(Hospital).where(Hospital.is_active.is_(True))):
        if not meets(hospital_level(h), params["coverage_level"]):
            continue
        if params["coverage_requires_designation"] and h.scheme_designated != "yes":
            continue
        out.append(Target(h.id, h.name, h.lat, h.lon))
    return out


def band_for(minutes: float | None, params: dict) -> str:
    if minutes is None:
        return "unreachable"
    if minutes <= params["green_max_min"]:
        return "green"
    if minutes <= params["golden_hour_min"]:
        return "amber"
    return "red"


def compute(db: Session, params: dict, extra: list[Target] | None = None) -> tuple[list[RoadSegment], list[dict], list[Target]]:
    segs = db.scalars(select(RoadSegment).order_by(RoadSegment.id)).all()
    targets = qualifying_targets(db, params) + list(extra or [])
    if not segs:
        return segs, [], targets
    nearest = get_router().nearest_target([(s.mid_lat, s.mid_lon) for s in segs],
                                          [(t.lat, t.lon) for t in targets])
    results = []
    for s, (ti, sec) in zip(segs, nearest):
        minutes = None if sec is None else round(sec / 60.0 * params["speed_factor"], 2)
        t = targets[ti] if ti is not None else None
        results.append({"segment_id": s.id, "minutes": minutes, "band": band_for(minutes, params),
                        "hospital_id": t.hospital_id if t else None, "hospital_name": t.name if t else None})
    return segs, results, targets


def _empty_bucket() -> dict:
    return {"total_km": 0.0, "green_km": 0.0, "amber_km": 0.0, "red_km": 0.0, "unreachable_km": 0.0, "segments": 0}


def _finish(b: dict) -> dict:
    tot = b["total_km"]
    out = {k: round(v, 2) if isinstance(v, float) else v for k, v in b.items()}
    out["coverage_pct"] = round((b["green_km"] + b["amber_km"]) / tot * 100, 1) if tot else 0.0
    out["gap_pct"] = round((b["red_km"] + b["unreachable_km"]) / tot * 100, 1) if tot else 0.0
    return out


def summarize(segs: list[RoadSegment], results: list[dict], n_targets: int, params: dict) -> dict:
    overall = _empty_bucket()
    by_d: dict[str, dict] = defaultdict(_empty_bucket)
    by_r: dict[str, dict] = defaultdict(_empty_bucket)
    mins = []
    for s, r in zip(segs, results):
        key = f"{r['band']}_km"
        for b in (overall, by_d[s.district or "Unassigned"],
                  by_r[s.road_ref or s.road_name or f"Unnamed {s.road_class}"]):
            b["total_km"] += s.length_km
            b[key] += s.length_km
            b["segments"] += 1
        if r["minutes"] is not None:
            mins.append(r["minutes"])
    mins.sort()
    return {
        "overall": _finish(overall),
        "by_district": sorted(({"name": k, **_finish(v)} for k, v in by_d.items()), key=lambda x: x["coverage_pct"]),
        "by_road": sorted(({"name": k, **_finish(v)} for k, v in by_r.items()), key=lambda x: x["coverage_pct"]),
        "qualifying_hospitals": n_targets,
        "median_minutes": mins[len(mins) // 2] if mins else None,
        "max_minutes": mins[-1] if mins else None,
        "params": params,
    }


def create_run(db: Session, user_id: int | None) -> CoverageRun:
    run = CoverageRun(status="pending", params=config_params(get_config(db)), created_by_id=user_id)
    db.add(run)
    db.commit()
    return run


def execute_run(run_id: int, session_factory=SessionLocal) -> None:
    """Compute and store a coverage run. Safe to call from a background task (opens its own session)."""
    with session_factory() as db:
        run = db.get(CoverageRun, run_id)
        if run is None:
            return
        run.status = "running"
        db.commit()
        try:
            segs, results, targets = compute(db, run.params)
            db.execute(delete(CoverageResult).where(CoverageResult.run_id == run.id))
            rows = [{"run_id": run.id, "segment_id": r["segment_id"], "hospital_id": r["hospital_id"],
                     "minutes": r["minutes"], "band": r["band"]} for r in results]
            for i in range(0, len(rows), 5000):
                db.execute(insert(CoverageResult), rows[i:i + 5000])
            run.summary = summarize(segs, results, len(targets), run.params)
            run.status = "completed"
        except Exception as exc:  # recorded on the run so the UI can show it
            log.exception("Coverage run %s failed", run_id)
            db.rollback()
            run = db.get(CoverageRun, run_id)
            run.status = "failed"
            run.error = str(exc)[:2000]
        run.finished_at = datetime.now(timezone.utc)
        db.commit()


def latest_completed(db: Session) -> CoverageRun | None:
    return db.scalars(select(CoverageRun).where(CoverageRun.status == "completed")
                      .order_by(CoverageRun.id.desc()).limit(1)).first()


def segments_geojson(db: Session, run: CoverageRun) -> dict:
    rows = db.execute(
        select(RoadSegment, CoverageResult.minutes, CoverageResult.band, Hospital.name)
        .join(CoverageResult, CoverageResult.segment_id == RoadSegment.id)
        .outerjoin(Hospital, Hospital.id == CoverageResult.hospital_id)
        .where(CoverageResult.run_id == run.id)).all()
    feats = []
    for s, minutes, band, hname in rows:
        feats.append({"type": "Feature", "id": s.id,
                      "geometry": {"type": "LineString", "coordinates": [[c[1], c[0]] for c in s.coords]},
                      "properties": {"id": s.id, "road": s.road_ref or s.road_name or s.road_class,
                                     "road_name": s.road_name, "district": s.district, "length_km": s.length_km,
                                     "minutes": minutes, "band": band, "hospital": hname}})
    return {"type": "FeatureCollection", "features": feats}


def gaps(db: Session, run: CoverageRun, limit: int = 20) -> list[dict]:
    """Join consecutive red/unreachable segments of the same road into stretches, worst first."""
    rows = db.execute(
        select(RoadSegment, CoverageResult.minutes, CoverageResult.band, Hospital.name)
        .join(CoverageResult, CoverageResult.segment_id == RoadSegment.id)
        .outerjoin(Hospital, Hospital.id == CoverageResult.hospital_id)
        .where(CoverageResult.run_id == run.id)
        .order_by(RoadSegment.way_id, RoadSegment.seq)).all()
    stretches: list[dict] = []
    cur = None
    for s, minutes, band, hname in rows:
        bad = band in ("red", "unreachable")
        if bad and cur and cur["_way"] == s.way_id and cur["_last_seq"] == s.seq - 1:
            cur["segments"].append(s.id)
            cur["length_km"] += s.length_km
            cur["coords"].extend(s.coords[1:])
            cur["_last_seq"] = s.seq
            if minutes is None or (cur["worst_minutes"] is not None and minutes > cur["worst_minutes"]):
                cur["worst_minutes"] = minutes
                cur["worst_point"] = [s.mid_lat, s.mid_lon]
                cur["nearest_hospital"] = hname
            if s.district and s.district not in cur["districts"]:
                cur["districts"].append(s.district)
        elif bad:
            cur = {"_way": s.way_id, "_last_seq": s.seq, "road": s.road_ref or s.road_name or s.road_class,
                   "road_name": s.road_name, "districts": [s.district] if s.district else [],
                   "segments": [s.id], "length_km": s.length_km, "worst_minutes": minutes,
                   "worst_point": [s.mid_lat, s.mid_lon], "nearest_hospital": hname, "coords": list(s.coords)}
            stretches.append(cur)
        else:
            cur = None
    for st in stretches:
        st.pop("_way"); st.pop("_last_seq")
        st["length_km"] = round(st["length_km"], 2)
        st["unreachable"] = st["worst_minutes"] is None
    stretches.sort(key=lambda x: (-(math.inf if x["worst_minutes"] is None else x["worst_minutes"]), -x["length_km"]))
    for i, st in enumerate(stretches[:limit], start=1):
        st["rank"] = i
    return stretches[:limit]


def what_if(db: Session, new_sites: list[dict]) -> dict:
    """Coverage if trauma centres were added at new_sites; nothing is saved."""
    params = config_params(get_config(db))
    extra = [Target(None, f"Proposed: {s.get('name') or f'site {i + 1}'}", s["lat"], s["lon"])
             for i, s in enumerate(new_sites)]
    segs, results, targets = compute(db, params, extra)
    proposed = summarize(segs, results, len(targets), params)
    router = get_router()
    unusable: list[str] = []
    if hasattr(router, "snap_many"):  # built-in engine: sites too far from any road cannot help coverage
        unusable = [t.name for t, sn in zip(extra, router.snap_many([(t.lat, t.lon) for t in extra])) if sn is None]
    base = latest_completed(db)
    if base is not None and base.params == params:
        base_bands = dict(db.execute(select(CoverageResult.segment_id, CoverageResult.band)
                                     .where(CoverageResult.run_id == base.id)).all())
        base_overall = base.summary["overall"]
    else:  # no run yet, or settings changed since the last run: compare like with like
        base = None
        _, base_results, base_targets = compute(db, params)
        base_bands = {r["segment_id"]: r["band"] for r in base_results}
        base_overall = summarize(segs, base_results, len(base_targets), params)["overall"]
    order = {"unreachable": 0, "red": 1, "amber": 2, "green": 3}
    seg_by_id = {s.id: s for s in segs}
    improved = []
    for r in results:
        before = base_bands.get(r["segment_id"])
        if before and order[r["band"]] > order[before]:
            s = seg_by_id[r["segment_id"]]
            improved.append({"segment_id": s.id, "before": before, "after": r["band"], "minutes": r["minutes"],
                             "length_km": s.length_km, "coordinates": [[c[1], c[0]] for c in s.coords]})
    return {"proposed": proposed, "baseline_run_id": base.id if base else None,
            "baseline_overall": base_overall,
            "improved_segments": improved,
            "improved_km": round(sum(i["length_km"] for i in improved), 2),
            "unusable_sites": unusable}
