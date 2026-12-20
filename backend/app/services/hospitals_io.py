"""Hospital import/export: CSV template and OpenStreetMap hospitals."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path

import osmium
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CONFIDENCE, DESIGNATION, Hospital
from ..routing.osm_import import haversine_m
from . import districts

CAPABILITIES = ("emergency_24x7", "has_ct", "has_xray", "general_surgery", "neurosurgery", "orthopaedics")
CSV_COLUMNS = ["id", "name", "address", "district", "phone", "lat", "lon", *CAPABILITIES,
               "scheme_designated", "data_confidence", "source", "notes"]
TRUE = {"yes", "y", "true", "1", "x"}
FALSE = {"no", "n", "false", "0", ""}


class CsvRowError(ValueError):
    pass


def _bool(v: str | None, col: str) -> bool:
    s = (v or "").strip().lower()
    if s in TRUE:
        return True
    if s in FALSE:
        return False
    raise CsvRowError(f"{col}: expected yes/no, got '{v}'")


def _row_to_fields(row: dict) -> dict:
    name = (row.get("name") or "").strip()
    if not name:
        raise CsvRowError("name is required")
    try:
        lat, lon = float(row.get("lat", "")), float(row.get("lon", ""))
    except ValueError:
        raise CsvRowError("lat and lon must be numbers") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise CsvRowError("lat/lon out of range")
    desig = (row.get("scheme_designated") or "unknown").strip().lower()
    conf = (row.get("data_confidence") or "unverified").strip().lower()
    if desig not in DESIGNATION:
        raise CsvRowError(f"scheme_designated must be one of {', '.join(DESIGNATION)}")
    if conf not in CONFIDENCE:
        raise CsvRowError(f"data_confidence must be one of {', '.join(CONFIDENCE)}")
    f = {"name": name[:255], "lat": lat, "lon": lon, "scheme_designated": desig, "data_confidence": conf}
    for c in CAPABILITIES:
        f[c] = _bool(row.get(c), c)
    for c in ("address", "district", "phone", "source", "notes"):
        v = (row.get(c) or "").strip()
        f[c] = v or None
    return f


def import_csv(db: Session, text: str) -> dict:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    missing = {"name", "lat", "lon"} - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")
    existing = db.scalars(select(Hospital)).all()
    created = updated = 0
    errors: list[dict] = []
    for line_no, row in enumerate(reader, start=2):
        try:
            fields = _row_to_fields(row)
        except CsvRowError as e:
            errors.append({"line": line_no, "error": str(e)})
            continue
        if not fields["district"]:
            fields["district"] = districts.district_for(db, fields["lat"], fields["lon"])
        target = None
        rid = (row.get("id") or "").strip()
        if rid:
            if not rid.isdigit() or (target := db.get(Hospital, int(rid))) is None:
                errors.append({"line": line_no, "error": f"id {rid} not found"})
                continue
        else:
            for h in existing:
                if h.name.lower() == fields["name"].lower() and \
                        haversine_m(h.lat, h.lon, fields["lat"], fields["lon"]) < 150:
                    target = h
                    break
        if fields["data_confidence"] == "verified":
            fields["last_verified_at"] = datetime.now(timezone.utc)
        if target:
            for k, v in fields.items():
                setattr(target, k, v)
            updated += 1
        else:
            h = Hospital(**fields)
            db.add(h)
            existing.append(h)
            created += 1
    db.commit()
    return {"created": created, "updated": updated, "errors": errors}


def import_csv_file(db: Session, path: str | Path) -> dict:
    return import_csv(db, Path(path).read_text(encoding="utf-8"))


def export_csv(hospitals: list[Hospital]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    w.writeheader()
    for h in hospitals:
        row = {c: getattr(h, c) for c in CSV_COLUMNS}
        for c in CAPABILITIES:
            row[c] = "yes" if row[c] else "no"
        w.writerow({k: "" if v is None else v for k, v in row.items()})
    return buf.getvalue()


def template_csv() -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    w.writeheader()
    w.writerow({"id": "", "name": "Example District Hospital", "address": "Main Road", "district": "",
                "phone": "", "lat": "18.5204", "lon": "73.8567", "emergency_24x7": "yes", "has_ct": "yes",
                "has_xray": "yes", "general_surgery": "yes", "neurosurgery": "no", "orthopaedics": "yes",
                "scheme_designated": "unknown", "data_confidence": "unverified",
                "source": "State health department list", "notes": "Replace this example row"})
    return buf.getvalue()


PHONE_MAX = 50  # matches Hospital.phone / HospitalOut.phone

def _fit_phone(raw: str | None) -> str | None:
    """Trim semicolon-separated OpenStreetMap phone tags to the database field size."""
    if not raw:
        return None
    out = ""
    for part in (x.strip() for x in raw.split(";")):
        if not part:
            continue
        candidate = part if not out else f"{out}; {part}"
        if len(candidate) > PHONE_MAX:
            break
        out = candidate
    return out or raw[:PHONE_MAX]


class _OsmHospitals(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.found: list[dict] = []

    def _add(self, kind: str, oid: int, tags, lat: float, lon: float):
        if tags.get("amenity") != "hospital" and tags.get("healthcare") != "hospital":
            return
        name = tags.get("name") or tags.get("name:en")
        if not name:
            return
        self.found.append({"osm_id": f"{kind}/{oid}", "name": name, "lat": lat, "lon": lon,
                           "phone": _fit_phone(tags.get("phone") or tags.get("contact:phone")),
                           "address": tags.get("addr:full") or tags.get("addr:city"),
                           "emergency_24x7": tags.get("emergency") == "yes"})

    def node(self, n):
        if n.location.valid():
            self._add("node", n.id, n.tags, n.location.lat, n.location.lon)

    def way(self, w):
        if "amenity" not in w.tags and "healthcare" not in w.tags:
            return
        pts = []
        for nd in w.nodes:
            try:
                if nd.location.valid():
                    pts.append((nd.location.lat, nd.location.lon))
            except osmium.InvalidLocationError:
                pass
        if pts:
            self._add("way", w.id, w.tags, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def import_osm_hospitals(db: Session, osm_file: str | Path) -> dict:
    """Add hospitals tagged in OpenStreetMap. Capabilities are unknown, so they start as low confidence
    with only the emergency flag from OSM; verify and update them before relying on them."""
    h = _OsmHospitals()
    h.apply_file(str(osm_file), locations=True)
    by_osm = {x.osm_id: x for x in db.scalars(select(Hospital).where(Hospital.osm_id.is_not(None)))}
    created = updated = 0
    for f in h.found:
        cur = by_osm.get(f["osm_id"])
        if cur:
            cur.name, cur.lat, cur.lon = f["name"][:255], f["lat"], f["lon"]
            cur.phone = f["phone"] if f["phone"] is not None else (cur.phone[:PHONE_MAX] if cur.phone else None)
            updated += 1
            continue
        db.add(Hospital(osm_id=f["osm_id"], name=f["name"][:255], lat=f["lat"], lon=f["lon"], phone=f["phone"],
                        address=f["address"], emergency_24x7=f["emergency_24x7"],
                        district=districts.district_for(db, f["lat"], f["lon"]),
                        scheme_designated="unknown", data_confidence="low", source="OpenStreetMap"))
        created += 1
    db.commit()
    return {"created": created, "updated": updated, "found": len(h.found)}
