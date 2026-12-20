from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import ANY_ROLE, require_roles
from ..models import Hospital, User
from ..schemas import HospitalCreate, HospitalOut, HospitalPage, HospitalUpdate
from ..services import districts, hospitals_io
from ..services.levels import hospital_level

router = APIRouter(prefix="/api/hospitals", tags=["hospitals"])
admin_only = require_roles("admin")
any_user = require_roles(*ANY_ROLE)
MAX_CSV_BYTES = 5 * 1024 * 1024


def to_out(h: Hospital) -> HospitalOut:
    out = HospitalOut.model_validate(h)
    out.level = hospital_level(h)
    return out


@router.get("", response_model=HospitalPage)
def list_hospitals(db: Session = Depends(get_db), _: User = Depends(any_user),
                   q: str | None = Query(None, max_length=100), district: str | None = None,
                   level: str | None = Query(None, pattern="^(L1|L2|L3|none)$"),
                   confidence: str | None = Query(None, pattern="^(verified|unverified|low)$"),
                   designated: str | None = Query(None, pattern="^(yes|no|unknown)$"),
                   include_inactive: bool = False,
                   limit: int = Query(100, ge=1, le=5000), offset: int = Query(0, ge=0)):
    stmt = select(Hospital)
    if not include_inactive:
        stmt = stmt.where(Hospital.is_active.is_(True))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Hospital.name).like(like), func.lower(Hospital.address).like(like)))
    if district:
        stmt = stmt.where(Hospital.district == district)
    if confidence:
        stmt = stmt.where(Hospital.data_confidence == confidence)
    if designated:
        stmt = stmt.where(Hospital.scheme_designated == designated)
    rows = db.scalars(stmt.order_by(Hospital.name)).all()
    if level:  # level is derived from capabilities, so filter in Python
        rows = [h for h in rows if (hospital_level(h) or "none") == level]
    return HospitalPage(items=[to_out(h) for h in rows[offset:offset + limit]], total=len(rows))


@router.get("/districts", response_model=list[str])
def list_districts(db: Session = Depends(get_db), _: User = Depends(any_user)):
    from ..models import District, RoadSegment
    names = set(db.scalars(select(District.name)).all())
    names |= {d for d in db.scalars(select(Hospital.district).distinct()) if d}
    names |= {d for d in db.scalars(select(RoadSegment.district).distinct()) if d}
    return sorted(names)


@router.get("/template.csv")
def csv_template(_: User = Depends(any_user)):
    return Response(hospitals_io.template_csv(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="hospitals_template.csv"'})


@router.get("/export.csv")
def csv_export(db: Session = Depends(get_db), _: User = Depends(any_user)):
    rows = db.scalars(select(Hospital).order_by(Hospital.id)).all()
    return Response(hospitals_io.export_csv(rows), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="hospitals.csv"'})


@router.post("/import", status_code=200)
async def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db), _: User = Depends(admin_only)):
    raw = await file.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "CSV file is larger than 5 MB")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "CSV must be UTF-8 encoded") from None
    try:
        return hospitals_io.import_csv(db, text)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e)) from None


@router.get("/{hospital_id}", response_model=HospitalOut)
def get_hospital(hospital_id: int, db: Session = Depends(get_db), _: User = Depends(any_user)):
    h = db.get(Hospital, hospital_id)
    if h is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hospital not found")
    return to_out(h)


def _apply(h: Hospital, body: HospitalCreate, db: Session) -> None:
    was_verified = h.data_confidence == "verified" if h.id else False
    for k, v in body.model_dump().items():
        setattr(h, k, v)
    if not h.district:
        h.district = districts.district_for(db, h.lat, h.lon)
    if h.data_confidence == "verified" and not was_verified:
        h.last_verified_at = datetime.now(timezone.utc)


@router.post("", response_model=HospitalOut, status_code=201)
def create_hospital(body: HospitalCreate, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    h = Hospital()
    _apply(h, body, db)
    db.add(h)
    db.commit()
    return to_out(h)


@router.put("/{hospital_id}", response_model=HospitalOut)
def update_hospital(hospital_id: int, body: HospitalUpdate, db: Session = Depends(get_db),
                    _: User = Depends(admin_only)):
    h = db.get(Hospital, hospital_id)
    if h is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hospital not found")
    _apply(h, body, db)
    db.commit()
    return to_out(h)


@router.delete("/{hospital_id}", status_code=204)
def delete_hospital(hospital_id: int, db: Session = Depends(get_db), _: User = Depends(admin_only)):
    h = db.get(Hospital, hospital_id)
    if h is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Hospital not found")
    db.delete(h)
    db.commit()
