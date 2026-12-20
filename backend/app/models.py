"""Database models.

Locations are stored as latitude/longitude columns; spatial work (snapping, point-in-polygon,
routing) is done in Python, so plain PostgreSQL (no PostGIS) or SQLite is enough.
"""
from datetime import datetime, timezone

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

ROLES = ("admin", "dispatcher", "planner")
DESIGNATION = ("yes", "no", "unknown")
CONFIDENCE = ("verified", "unverified", "low")
BANDS = ("green", "amber", "red", "unreachable")
RUN_STATUS = ("pending", "running", "completed", "failed")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(f"role IN {ROLES}", name="ck_users_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class District(Base):
    __tablename__ = "districts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    geometry: Mapped[dict] = mapped_column(JSON)  # GeoJSON Polygon / MultiPolygon


class Hospital(Base):
    __tablename__ = "hospitals"
    __table_args__ = (
        CheckConstraint(f"scheme_designated IN {DESIGNATION}", name="ck_hosp_designated"),
        CheckConstraint(f"data_confidence IN {CONFIDENCE}", name="ck_hosp_confidence"),
        CheckConstraint("lat BETWEEN -90 AND 90 AND lon BETWEEN -180 AND 180", name="ck_hosp_coords"),
        Index("ix_hospitals_latlon", "lat", "lon"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    district: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)

    emergency_24x7: Mapped[bool] = mapped_column(Boolean, default=False)
    has_ct: Mapped[bool] = mapped_column(Boolean, default=False)
    has_xray: Mapped[bool] = mapped_column(Boolean, default=False)
    general_surgery: Mapped[bool] = mapped_column(Boolean, default=False)
    neurosurgery: Mapped[bool] = mapped_column(Boolean, default=False)
    orthopaedics: Mapped[bool] = mapped_column(Boolean, default=False)

    scheme_designated: Mapped[str] = mapped_column(String(10), default="unknown")
    data_confidence: Mapped[str] = mapped_column(String(12), default="unverified")
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    osm_id: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ScoringConfig(Base):
    """Single-row table of tunable parameters (id is always 1)."""
    __tablename__ = "scoring_config"
    __table_args__ = (CheckConstraint("id = 1", name="ck_config_singleton"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    speed_factor: Mapped[float] = mapped_column(Float, default=1.3)
    non_designated_penalty_min: Mapped[float] = mapped_column(Float, default=15.0)
    low_confidence_penalty_min: Mapped[float] = mapped_column(Float, default=10.0)
    golden_hour_min: Mapped[float] = mapped_column(Float, default=60.0)
    green_max_min: Mapped[float] = mapped_column(Float, default=30.0)
    coverage_level: Mapped[str] = mapped_column(String(4), default="L1")
    coverage_requires_designation: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RoadSegment(Base):
    """~1 km piece of a highway, used as a coverage sample."""
    __tablename__ = "road_segments"
    __table_args__ = (UniqueConstraint("way_id", "seq", name="uq_segment_way_seq"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    way_id: Mapped[int] = mapped_column(BigInteger, index=True)
    seq: Mapped[int] = mapped_column(Integer)
    road_ref: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    road_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    road_class: Mapped[str] = mapped_column(String(30))
    district: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    length_km: Mapped[float] = mapped_column(Float)
    mid_lat: Mapped[float] = mapped_column(Float)
    mid_lon: Mapped[float] = mapped_column(Float)
    coords: Mapped[list] = mapped_column(JSON)  # [[lat, lon], ...]


class CoverageRun(Base):
    __tablename__ = "coverage_runs"
    __table_args__ = (CheckConstraint(f"status IN {RUN_STATUS}", name="ck_run_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(12), default="pending")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    results: Mapped[list["CoverageResult"]] = relationship(back_populates="run", cascade="all, delete-orphan",
                                                         passive_deletes=True)


class CoverageResult(Base):
    __tablename__ = "coverage_results"
    __table_args__ = (
        UniqueConstraint("run_id", "segment_id", name="uq_result_run_segment"),
        CheckConstraint(f"band IN {BANDS}", name="ck_result_band"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("coverage_runs.id", ondelete="CASCADE"), index=True)
    segment_id: Mapped[int] = mapped_column(ForeignKey("road_segments.id", ondelete="CASCADE"))
    hospital_id: Mapped[int | None] = mapped_column(ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    minutes: Mapped[float | None] = mapped_column(Float, nullable=True)
    band: Mapped[str] = mapped_column(String(12))

    run: Mapped[CoverageRun] = relationship(back_populates="results")


class DispatchLog(Base):
    __tablename__ = "dispatch_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    severity: Mapped[str] = mapped_column(String(12))
    recommended_hospital_id: Mapped[int | None] = mapped_column(
        ForeignKey("hospitals.id", ondelete="SET NULL"), nullable=True)
    eta_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    golden_hour_gap: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
