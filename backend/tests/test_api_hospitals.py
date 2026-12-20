"""Hospital CRUD, filters, levels and CSV import/export."""
import pytest

from app.services.levels import hospital_level, meets

BASE = {"name": "Test Hospital", "lat": 18.53, "lon": 70.52, "emergency_24x7": True, "has_ct": True,
        "has_xray": True, "general_surgery": True, "neurosurgery": False, "orthopaedics": True,
        "scheme_designated": "yes", "data_confidence": "verified"}


class H:
    def __init__(self, **kw):
        self.__dict__.update({"emergency_24x7": False, "has_ct": False, "has_xray": False,
                              "general_surgery": False, "neurosurgery": False, "orthopaedics": False, **kw})


@pytest.mark.parametrize("caps,level", [
    ({}, None),
    ({"has_ct": True, "general_surgery": True, "neurosurgery": True}, None),  # no 24x7 emergency
    ({"emergency_24x7": True}, "L3"),
    ({"emergency_24x7": True, "has_xray": True, "general_surgery": True}, "L2"),
    ({"emergency_24x7": True, "has_ct": True, "general_surgery": True, "orthopaedics": True}, "L1"),
    ({"emergency_24x7": True, "has_ct": True, "general_surgery": True}, "L3"),  # CT but no neuro/ortho, no x-ray
])
def test_levels(caps, level):
    assert hospital_level(H(**caps)) == level


def test_meets():
    assert meets("L1", "L2") and meets("L2", "L2") and not meets("L3", "L2") and not meets(None, "L3")


def test_crud_and_district_autofill(client, auth):
    h = auth("admin")
    r = client.post("/api/hospitals", json=BASE, headers=h)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["level"] == "L1" and body["district"] == "Demo Central" and body["last_verified_at"]
    hid = body["id"]
    upd = {**BASE, "name": "Renamed", "has_ct": False}
    r = client.put(f"/api/hospitals/{hid}", json=upd, headers=h)
    assert r.json()["name"] == "Renamed" and r.json()["level"] == "L2"
    assert client.get(f"/api/hospitals/{hid}", headers=auth("planner")).status_code == 200
    assert client.delete(f"/api/hospitals/{hid}", headers=h).status_code == 204
    assert client.get(f"/api/hospitals/{hid}", headers=h).status_code == 404
    assert client.put(f"/api/hospitals/{hid}", json=upd, headers=h).status_code == 404


@pytest.mark.parametrize("bad", [{"lat": 95}, {"lon": 200}, {"name": "   "}, {"scheme_designated": "maybe"},
                                 {"data_confidence": "high"}])
def test_validation(client, auth, bad):
    r = client.post("/api/hospitals", json={**BASE, **bad}, headers=auth("admin"))
    assert r.status_code == 422 and r.json()["detail"]


def test_list_filters(client, auth):
    h = auth("dispatcher")
    all_ = client.get("/api/hospitals", headers=h).json()
    assert all_["total"] >= 12
    l1 = client.get("/api/hospitals?level=L1", headers=h).json()["items"]
    assert l1 and all(x["level"] == "L1" for x in l1)
    none = client.get("/api/hospitals?level=none", headers=h).json()["items"]
    assert [x["name"] for x in none] == ["Indrapuri Nursing Home"]
    q = client.get("/api/hospitals?q=chandpur", headers=h).json()["items"]
    assert [x["name"] for x in q] == ["Chandpur General Hospital"]
    low = client.get("/api/hospitals?confidence=low", headers=h).json()["items"]
    assert all(x["data_confidence"] == "low" for x in low) and len(low) == 2
    page = client.get("/api/hospitals?limit=5&offset=5", headers=h).json()
    assert len(page["items"]) == 5 and page["total"] == all_["total"]
    assert "Demo North" in client.get("/api/hospitals/districts", headers=h).json()


def test_csv_import_export(client, auth):
    h = auth("admin")
    tmpl = client.get("/api/hospitals/template.csv", headers=h)
    assert tmpl.status_code == 200 and tmpl.text.startswith("id,name,")
    csv_text = (
        "name,lat,lon,emergency_24x7,has_ct,has_xray,general_surgery,neurosurgery,orthopaedics,"
        "scheme_designated,data_confidence\n"
        "CSV Hospital One,18.9,70.9,yes,no,yes,yes,no,no,yes,verified\n"
        "Bad Coords,abc,70.9,yes,no,no,no,no,no,yes,verified\n"
        "Bad Flag,18.9,70.9,perhaps,no,no,no,no,no,yes,verified\n"
        ",18.9,70.9,yes,no,no,no,no,no,yes,verified\n"
    )
    r = client.post("/api/hospitals/import", files={"file": ("h.csv", csv_text, "text/csv")}, headers=h)
    res = r.json()
    assert r.status_code == 200 and res["created"] == 1 and len(res["errors"]) == 3
    assert {e["line"] for e in res["errors"]} == {3, 4, 5}
    # same name close by -> update, not duplicate
    r = client.post("/api/hospitals/import", files={"file": ("h.csv", csv_text.replace("yes,verified\nBad", "no,verified\nBad", 1),
                                                             "text/csv")}, headers=h)
    assert r.json()["created"] == 0 and r.json()["updated"] == 1
    found = client.get("/api/hospitals?q=CSV Hospital One", headers=h).json()["items"]
    assert len(found) == 1 and found[0]["scheme_designated"] == "no" and found[0]["level"] == "L2"
    assert found[0]["district"] == "Demo North"
    exp = client.get("/api/hospitals/export.csv", headers=h).text
    assert "CSV Hospital One" in exp
    # missing required column, wrong encoding, non-admin
    assert client.post("/api/hospitals/import", files={"file": ("h.csv", "foo,bar\n1,2\n", "text/csv")},
                       headers=h).status_code == 400
    assert client.post("/api/hospitals/import", files={"file": ("h.csv", b"\xff\xfe\x00bad", "text/csv")},
                       headers=h).status_code == 400
    assert client.post("/api/hospitals/import", files={"file": ("h.csv", csv_text, "text/csv")},
                       headers=auth("dispatcher")).status_code == 403
    client.delete(f"/api/hospitals/{found[0]['id']}", headers=h)


def test_osm_phone_tag_is_capped_to_model_limit():
    from app.services.hospitals_io import PHONE_MAX, _fit_phone
    value = _fit_phone("02222611667; 02222611654; 02222611632; 02222611688; 02222611699")
    assert value is not None and len(value) <= PHONE_MAX
    assert value.startswith("02222611667; 02222611654")
    assert _fit_phone(None) is None
    assert _fit_phone("123") == "123"
    assert len(_fit_phone("9" * 80)) == PHONE_MAX
