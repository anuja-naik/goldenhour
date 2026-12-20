# GoldenHour API reference

Base path: `/api`. Interactive documentation (Swagger UI) is served at **`/docs`** when the server is running. The machine-readable spec is in [`openapi.json`](openapi.json).

**Authentication.** Get a token from `POST /api/auth/login` and send it as `Authorization: Bearer <token>`. Tokens expire after `ACCESS_TOKEN_MINUTES` (default 8 h).

**Errors** are JSON: `{"detail": "readable message"}`. Validation errors (`422`) also include `errors: [{field, message}]`.

| Status | Meaning |
|---|---|
| 401 | Missing, invalid or expired token; or wrong login |
| 403 | Your role cannot do this |
| 404 | Not found, or no completed coverage run yet |
| 409 | Conflict (duplicate email; a coverage run already in progress) |
| 422 | Invalid input, or the request cannot be answered (e.g. crash point too far from any road) |
| 429 | Too many failed logins |
| 503 | Routing not available (road network not imported, or OSRM unreachable) |

Roles: **A** = admin, **D** = dispatcher, **P** = planner.

## Auth

| Method & path | Roles | Description |
|---|---|---|
| `POST /api/auth/login` | public | Body `{email, password}` → `{access_token, token_type, user}` |
| `POST /api/auth/token` | public | Same, as an OAuth2 form (used by `/docs`) |
| `GET /api/auth/me` | any | Current user |
| `POST /api/auth/change-password` | any | `{current_password, new_password}` (min 8 chars) → `204` |

## Users

| Method & path | Roles | Description |
|---|---|---|
| `GET /api/users` | A | List users |
| `POST /api/users` | A | `{email, full_name, role, password}` → `201`; `409` if email exists |
| `PATCH /api/users/{id}` | A | Any of `{full_name, role, is_active, password}`; the last active admin is protected (`400`) |
| `DELETE /api/users/{id}` | A | `204`; cannot delete yourself or the last admin |

## Hospitals

| Method & path | Roles | Description |
|---|---|---|
| `GET /api/hospitals` | A D P | Filters: `q`, `district`, `level` (L1/L2/L3/none), `confidence`, `designated`, `include_inactive`, `limit` (≤ 5000), `offset` → `{items, total}` |
| `GET /api/hospitals/{id}` | A D P | One hospital, with computed `level` |
| `POST /api/hospitals` | A | Create (district filled from boundaries if blank) → `201` |
| `PUT /api/hospitals/{id}` | A | Replace all fields |
| `DELETE /api/hospitals/{id}` | A | `204` (past dispatch logs keep their saved copy) |
| `GET /api/hospitals/districts` | A D P | Known district names |
| `GET /api/hospitals/template.csv` | A D P | CSV template |
| `GET /api/hospitals/export.csv` | A D P | All hospitals as CSV |
| `POST /api/hospitals/import` | A | Multipart `file` (UTF-8 CSV ≤ 5 MB) → `{created, updated, errors: [{line, error}]}` |

Hospital fields: `name, address, district, phone, lat, lon, emergency_24x7, has_ct, has_xray, general_surgery, neurosurgery, orthopaedics, scheme_designated (yes|no|unknown), data_confidence (verified|unverified|low), source, notes, is_active`. Responses add `id, level, osm_id, last_verified_at, updated_at`.

## Settings and status

| Method & path | Roles | Description |
|---|---|---|
| `GET /api/config` | A D P | Scoring and coverage settings |
| `PUT /api/config` | A | `{speed_factor 0.5–3, non_designated_penalty_min, low_confidence_penalty_min, golden_hour_min, green_max_min (< golden hour), coverage_level, coverage_requires_designation}` |
| `GET /api/network/status` | A D P | Whether routing is ready, graph size, source file, highway km, `is_demo` |
| `GET /api/severities` | A D P | Severity options and required levels |
| `GET /api/health` | public | `{"status": "ok"}` (checks the database) |

## Coverage

| Method & path | Roles | Description |
|---|---|---|
| `POST /api/coverage/runs` | A | Start a run → `202` with the run (`pending`); poll it until `completed`/`failed` |
| `GET /api/coverage/runs` | A D P | Recent runs |
| `GET /api/coverage/runs/{id}` | A D P | One run with `summary` |
| `GET /api/coverage/latest` | A D P | Latest completed run (`404` if none) |
| `GET /api/coverage/segments?run_id=` | A D P | GeoJSON FeatureCollection of segments (`[lon, lat]` order) with `band, minutes, district, road, hospital` |
| `GET /api/coverage/gaps?limit=20&run_id=` | A D P | Ranked gap stretches: `rank, road, districts, length_km, worst_minutes, worst_point, nearest_hospital, coords` |
| `POST /api/coverage/what-if` | A P | `{sites: [{lat, lon, name?}]}` (1–20) → `{proposed, baseline_overall, improved_segments, improved_km, unusable_sites}`; nothing is saved |

Run `summary`: `overall` (km per band, `coverage_pct`, `gap_pct`), `by_district[]`, `by_road[]` (worst first), `qualifying_hospitals`, `median_minutes`, `max_minutes`, `params`.

## Dispatch

| Method & path | Roles | Description |
|---|---|---|
| `POST /api/dispatch` | A D | `{lat, lon, severity: critical|serious|minor}` |
| `GET /api/dispatch/history?limit=25` | A D | Recent dispatches (routes not stored) |

Example:
```bash
curl -s -X POST localhost:8000/api/dispatch -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"lat":18.55,"lon":70.10,"severity":"critical"}'
```
Response (abridged, fictional demo data):
```json
{
  "severity": "critical", "required_level": "L1",
  "recommendations": [
    {"hospital": {"id": 1, "name": "Demo City Trauma Centre", "level": "L1", "scheme_designated": "yes", "data_confidence": "verified"},
     "eta_min": 53.9, "score": 53.9, "penalties": {}, "within_golden_hour": true, "distance_km": 43.9,
     "route": [[18.55, 70.1], [18.5508, 70.1012], "..."]},
    {"hospital": {"name": "Demo City Private Hospital", "...": "..."}, "eta_min": 54.3, "score": 69.3,
     "penalties": {"not_scheme_designated": 15.0}}
  ],
  "nearest_any": {"hospital": {"name": "Arvali Sub-District Hospital", "level": "L2"}, "eta_min": 8.1, "meets_severity": false},
  "nearest_is_recommended": false, "time_cost_vs_nearest_min": 45.8,
  "golden_hour_gap": false, "stabilise_first": null,
  "params": {"speed_factor": 1.3, "golden_hour_min": 60, "non_designated_penalty_min": 15, "low_confidence_penalty_min": 10},
  "router": "builtin", "log_id": 24
}
```
`stabilise_first` is set when no suitable hospital is within the golden hour but a nearer emergency facility is.
