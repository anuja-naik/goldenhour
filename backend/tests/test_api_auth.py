"""Authentication, authorization and user management."""
from tests.conftest import PASSWORD


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_login_and_me(client, auth):
    r = client.get("/api/auth/me", headers=auth("dispatcher"))
    assert r.status_code == 200 and r.json()["role"] == "dispatcher"


def test_login_case_insensitive_email(client):
    r = client.post("/api/auth/login", json={"email": "ADMIN@test.local", "password": PASSWORD})
    assert r.status_code == 200


def test_bad_password_and_unknown_user(client):
    assert client.post("/api/auth/login", json={"email": "admin@test.local", "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@test.local", "password": "x"}).status_code == 401


def test_invalid_email_is_validation_error(client):
    r = client.post("/api/auth/login", json={"email": "not-an-email", "password": "x"})
    assert r.status_code == 422 and "email" in r.json()["detail"]


def test_rate_limit_after_repeated_failures(client):
    body = {"email": "ratelimit@test.local", "password": "wrong"}
    codes = [client.post("/api/auth/login", json=body).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_requires_token(client):
    for path in ("/api/hospitals", "/api/coverage/latest", "/api/config", "/api/network/status"):
        assert client.get(path).status_code == 401
    assert client.get("/api/hospitals", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_role_permissions(client, auth):
    hosp = {"name": "X", "lat": 18.5, "lon": 70.5}
    assert client.post("/api/hospitals", json=hosp, headers=auth("dispatcher")).status_code == 403
    assert client.post("/api/hospitals", json=hosp, headers=auth("planner")).status_code == 403
    assert client.post("/api/dispatch", json={"lat": 18.5, "lon": 70.5, "severity": "critical"},
                       headers=auth("planner")).status_code == 403
    assert client.post("/api/coverage/what-if", json={"sites": [{"lat": 18.5, "lon": 70.5}]},
                       headers=auth("dispatcher")).status_code == 403
    assert client.get("/api/users", headers=auth("dispatcher")).status_code == 403
    assert client.put("/api/config", json={}, headers=auth("planner")).status_code == 403
    assert client.post("/api/coverage/runs", headers=auth("planner")).status_code == 403


def test_user_crud_and_last_admin_protection(client, auth):
    h = auth("admin")
    r = client.post("/api/users", json={"email": "new@test.local", "full_name": "New Person", "role": "planner",
                                        "password": "LongEnough1"}, headers=h)
    assert r.status_code == 201
    uid = r.json()["id"]
    assert client.post("/api/users", json={"email": "NEW@test.local", "full_name": "Dup", "role": "planner",
                                           "password": "LongEnough1"}, headers=h).status_code == 409
    assert client.post("/api/users", json={"email": "short@test.local", "full_name": "S", "role": "planner",
                                           "password": "short"}, headers=h).status_code == 422
    r = client.patch(f"/api/users/{uid}", json={"role": "dispatcher"}, headers=h)
    assert r.json()["role"] == "dispatcher"
    # new user can log in, then is deactivated and can no longer use their token
    tok = client.post("/api/auth/login", json={"email": "new@test.local", "password": "LongEnough1"}).json()["access_token"]
    client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=h)
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"}).status_code == 401
    assert client.delete(f"/api/users/{uid}", headers=h).status_code == 204

    me = client.get("/api/auth/me", headers=h).json()
    assert client.delete(f"/api/users/{me['id']}", headers=h).status_code == 400
    assert client.patch(f"/api/users/{me['id']}", json={"role": "planner"}, headers=h).status_code == 400


def test_change_password(client, auth):
    h = auth("admin")
    client.post("/api/users", json={"email": "pw@test.local", "full_name": "Pw", "role": "planner",
                                    "password": "FirstPass1"}, headers=h)
    tok = client.post("/api/auth/login", json={"email": "pw@test.local", "password": "FirstPass1"}).json()["access_token"]
    hh = {"Authorization": f"Bearer {tok}"}
    assert client.post("/api/auth/change-password", json={"current_password": "wrong", "new_password": "SecondPass2"},
                       headers=hh).status_code == 400
    assert client.post("/api/auth/change-password", json={"current_password": "FirstPass1",
                                                          "new_password": "SecondPass2"}, headers=hh).status_code == 204
    assert client.post("/api/auth/login", json={"email": "pw@test.local", "password": "SecondPass2"}).status_code == 200
