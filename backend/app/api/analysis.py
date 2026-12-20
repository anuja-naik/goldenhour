"""Coverage, gaps, what-if, dispatch, configuration and network status endpoints."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import ANY_ROLE, require_roles
from ..models import CoverageRun, DispatchLog, User
from ..routing.engine import RoutingUnavailable
from ..schemas import ConfigIn, ConfigOut, DispatchIn, DispatchLogOut, RunOut, WhatIfIn
from ..services import coverage as cov
from ..services.dispatch import DispatchError, run_dispatch
from ..services.levels import SEVERITY_LABEL, SEVERITY_LEVEL
from ..services.network import get_config, network_status

router = APIRouter(prefix="/api", tags=["analysis"])
any_user = require_roles(*ANY_ROLE)
admin_only = require_roles("admin")
planners = require_roles("admin", "planner")
dispatchers = require_roles("admin", "dispatcher")


def _routing_error(e: Exception) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e))


# ---------------------------------------------------------------- configuration and status

@router.get("/config", response_model=ConfigOut)
def read_config(db: Session = Depends(get_db), _: User = Depends(any_user)):
    return get_config(db)


@router.put("/config", response_model=ConfigOut)
def write_config(body: ConfigIn, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    cfg = get_config(db)
    for k, v in body.model_dump().items():
        setattr(cfg, k, v)
    db.commit()
    return cfg


@router.get("/network/status")
def read_network_status(db: Session = Depends(get_db), _: User = Depends(any_user)):
    return network_status(db)


@router.get("/severities")
def severities(_: User = Depends(any_user)):
    return [{"value": k, "required_level": v, "label": SEVERITY_LABEL[k]} for k, v in SEVERITY_LEVEL.items()]


# ---------------------------------------------------------------- coverage

@router.get("/coverage/runs", response_model=list[RunOut])
def list_runs(db: Session = Depends(get_db), _: User = Depends(any_user), limit: int = Query(20, ge=1, le=100)):
    return db.scalars(select(CoverageRun).order_by(CoverageRun.id.desc()).limit(limit)).all()


@router.post("/coverage/runs", response_model=RunOut, status_code=202)
def start_run(background: BackgroundTasks, db: Session = Depends(get_db), user: User = Depends(admin_only)):
    busy = db.scalars(select(CoverageRun).where(CoverageRun.status.in_(("pending", "running")))).first()
    if busy:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Coverage run {busy.id} is already in progress")
    status_ = network_status(db)
    if not status_["ready"]:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, status_.get("message", "Routing not ready"))
    if status_["segments"] == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No highway segments imported yet")
    run = cov.create_run(db, user.id)
    background.add_task(cov.execute_run, run.id)
    return run


def _run_or_latest(db: Session, run_id: int | None) -> CoverageRun:
    run = db.get(CoverageRun, run_id) if run_id else cov.latest_completed(db)
    if run is None or run.status != "completed":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No completed coverage run yet")
    return run


@router.get("/coverage/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, db: Session = Depends(get_db), _: User = Depends(any_user)):
    run = db.get(CoverageRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    return run


@router.get("/coverage/latest", response_model=RunOut)
def latest(db: Session = Depends(get_db), _: User = Depends(any_user)):
    return _run_or_latest(db, None)


@router.get("/coverage/segments")
def segments(run_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(any_user)):
    return cov.segments_geojson(db, _run_or_latest(db, run_id))


@router.get("/coverage/gaps")
def coverage_gaps(run_id: int | None = None, limit: int = Query(20, ge=1, le=200),
                  db: Session = Depends(get_db), _: User = Depends(any_user)):
    run = _run_or_latest(db, run_id)
    return {"run_id": run.id, "gaps": cov.gaps(db, run, limit)}


@router.post("/coverage/what-if")
def what_if(body: WhatIfIn, db: Session = Depends(get_db), _: User = Depends(planners)):
    try:
        return cov.what_if(db, [s.model_dump() for s in body.sites])
    except RoutingUnavailable as e:
        raise _routing_error(e) from None


# ---------------------------------------------------------------- dispatch

@router.post("/dispatch")
def dispatch(body: DispatchIn, db: Session = Depends(get_db), user: User = Depends(dispatchers)):
    try:
        return run_dispatch(db, get_config(db), body.lat, body.lon, body.severity, user.id)
    except RoutingUnavailable as e:
        raise _routing_error(e) from None
    except DispatchError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None


@router.get("/dispatch/history", response_model=list[DispatchLogOut])
def dispatch_history(db: Session = Depends(get_db), _: User = Depends(dispatchers),
                     limit: int = Query(25, ge=1, le=200)):
    return db.scalars(select(DispatchLog).order_by(DispatchLog.id.desc()).limit(limit)).all()
