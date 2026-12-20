"""Application settings, read from environment variables (or a .env file)."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

INSECURE_DEFAULT_SECRET = "dev-only-change-me"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(PROJECT_DIR / ".env", BACKEND_DIR / ".env"),
                                      env_file_encoding="utf-8", extra="ignore")

    env: str = "development"  # development | test | production
    database_url: str = f"sqlite:///{(PROJECT_DIR / 'data' / 'goldenhour.db').as_posix()}"

    secret_key: str = INSECURE_DEFAULT_SECRET
    access_token_minutes: int = 480
    cors_origins: str = "http://localhost:5173"

    data_dir: Path = PROJECT_DIR / "data"
    static_dir: Path | None = PROJECT_DIR / "frontend" / "dist"

    router: str = "builtin"  # builtin | osrm
    osrm_url: str | None = None
    osrm_timeout_s: float = 30.0

    # Network import defaults
    snap_max_km: float = 15.0
    access_speed_kmh: float = 20.0  # speed assumed for the straight-line hop to/from the road network

    login_max_attempts: int = 10
    login_window_s: int = 300

    @field_validator("static_dir", mode="before")
    @classmethod
    def _static(cls, v):
        return None if v in ("", None) else v

    @field_validator("router")
    @classmethod
    def _router(cls, v: str) -> str:
        v = v.lower().strip()
        if v not in {"builtin", "osrm"}:
            raise ValueError("ROUTER must be 'builtin' or 'osrm'")
        return v

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if self.env == "production" and self.secret_key == INSECURE_DEFAULT_SECRET:
            raise ValueError("SECRET_KEY must be set to a strong random value in production")
        if self.router == "osrm" and not self.osrm_url:
            raise ValueError("OSRM_URL is required when ROUTER=osrm")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def graph_path(self) -> Path:
        return self.data_dir / "road_graph.npz"


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
