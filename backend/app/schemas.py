from datetime import datetime
from typing import Literal

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "dispatcher", "planner"]
Designation = Literal["yes", "no", "unknown"]
Confidence = Literal["verified", "unverified", "low"]
Severity = Literal["critical", "serious", "minor"]
Level = Literal["L1", "L2", "L3"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 255 or not _EMAIL_RE.match(v):
        raise ValueError("value is not a valid email address")
    return v


# Accepts internal domains such as name@hospital.local, which strict validators reject.
Email = Annotated[str, AfterValidator(_email)]


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    email: Email
    full_name: str = Field(min_length=1, max_length=200)
    role: Role
    password: str = Field(min_length=8, max_length=200)


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=200)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=200)


class HospitalBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    address: str | None = Field(default=None, max_length=1000)
    district: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=50)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    emergency_24x7: bool = False
    has_ct: bool = False
    has_xray: bool = False
    general_surgery: bool = False
    neurosurgery: bool = False
    orthopaedics: bool = False
    scheme_designated: Designation = "unknown"
    data_confidence: Confidence = "unverified"
    source: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=4000)
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be blank")
        return v


class HospitalCreate(HospitalBase):
    pass


class HospitalUpdate(HospitalBase):
    pass


class HospitalOut(HospitalBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    level: Level | None = None
    osm_id: str | None = None
    last_verified_at: datetime | None = None
    updated_at: datetime


class HospitalPage(BaseModel):
    items: list[HospitalOut]
    total: int


class ConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    speed_factor: float
    non_designated_penalty_min: float
    low_confidence_penalty_min: float
    golden_hour_min: float
    green_max_min: float
    coverage_level: Level
    coverage_requires_designation: bool
    updated_at: datetime


class ConfigIn(BaseModel):
    speed_factor: float = Field(ge=0.5, le=3.0)
    non_designated_penalty_min: float = Field(ge=0, le=120)
    low_confidence_penalty_min: float = Field(ge=0, le=120)
    golden_hour_min: float = Field(ge=10, le=240)
    green_max_min: float = Field(ge=5, le=240)
    coverage_level: Level
    coverage_requires_designation: bool

    @field_validator("green_max_min")
    @classmethod
    def _green(cls, v, info):
        gh = info.data.get("golden_hour_min")
        if gh is not None and v >= gh:
            raise ValueError("green threshold must be below the golden-hour threshold")
        return v


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: str
    params: dict
    summary: dict | None
    error: str | None
    started_at: datetime
    finished_at: datetime | None


class DispatchIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    severity: Severity


class SiteIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    name: str | None = Field(default=None, max_length=120)


class WhatIfIn(BaseModel):
    sites: list[SiteIn] = Field(min_length=1, max_length=20)


class DispatchLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    lat: float
    lon: float
    severity: str
    recommended_hospital_id: int | None
    eta_min: float | None
    golden_hour_gap: bool
    result: dict
    created_at: datetime
    user_id: int | None


TokenOut.model_rebuild()
