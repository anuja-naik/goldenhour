"""Test setup.

Uses TEST_DATABASE_URL if set (for example a PostgreSQL database), otherwise a temporary SQLite file.
The schema is created with the real Alembic migrations and the fictional demo region is loaded once.
"""
import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="goldenhour-test-"))
os.environ["ENV"] = "test"
os.environ["DATA_DIR"] = str(_tmp / "data")
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{(_tmp / 'test.db').as_posix()}")
os.environ["SECRET_KEY"] = "test-secret-key-for-unit-tests-only-0123456789"
os.environ["STATIC_DIR"] = ""
os.environ["ROUTER"] = "builtin"
os.environ["LOGIN_MAX_ATTEMPTS"] = "5"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402

PASSWORD = "Password123!"
USERS = {"admin": "admin@test.local", "dispatcher": "dispatch@test.local", "planner": "planner@test.local"}


def _reset_schema():
    with engine.begin() as c:
        if engine.dialect.name == "postgresql":
            c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    if engine.dialect.name != "postgresql":
        Base.metadata.drop_all(engine)
        with engine.begin() as c:
            c.execute(text("DROP TABLE IF EXISTS alembic_version"))


@pytest.fixture(scope="session", autouse=True)
def seeded():
    from app import cli
    from app.models import User
    from app.security import hash_password
    _reset_schema()
    cli.cmd_init_db(None)
    cli.cmd_seed_demo(None)
    with SessionLocal() as db:
        for role, email in USERS.items():
            db.add(User(email=email, full_name=role.title(), role=role, password_hash=hash_password(PASSWORD)))
        db.commit()
    yield
    engine.dispose()


@pytest.fixture(scope="session")
def client():
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def tokens(client):
    out = {}
    for role, email in USERS.items():
        r = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        out[role] = r.json()["access_token"]
    return out


@pytest.fixture
def auth(tokens):
    def _h(role: str) -> dict:
        return {"Authorization": f"Bearer {tokens[role]}"}
    return _h


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


@pytest.fixture(scope="session")
def demo_files():
    from app.config import get_settings
    return {"osm": get_settings().data_dir / "demo" / "demo_region.osm",
            "hospitals": get_settings().data_dir / "demo" / "demo_hospitals.csv"}
