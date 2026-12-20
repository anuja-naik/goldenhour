# GoldenHour architecture

## Overview

```
Browser (React + Leaflet)
   │  HTTPS, JSON, Bearer token
   ▼
FastAPI app ──────────────► PostgreSQL (or SQLite)
   │  api/        auth, users, hospitals, analysis
   │  services/   coverage, dispatch, levels, hospitals_io, districts, network
   │  routing/    built-in router (SciPy) ──► data/road_graph.npz
   │              OSRM client (optional) ───► osrm-routed
   ▼
CLI (python -m app.cli): migrations, users, data import, coverage runs
```

One process serves both the API (`/api/*`) and the built single-page app; any other path returns `index.html`.

## Components

| Component | Responsibility |
|---|---|
| `routing/osm_import.py` | Reads an OSM file with pyosmium. Keeps routable road classes, splits ways at junctions into *pieces*, densifies piece geometry to ≤ 200 m steps, computes travel time per piece from the road class (capped by `maxspeed`), handles one-way roads, marks the largest connected component, and cuts coverage roads into ~1 km segments. Writes everything to one compressed NumPy file, using an atomic swap. |
| `routing/engine.py` | `BuiltinRouter` loads the graph into SciPy sparse matrices and a k-d tree of road vertices. `OSRMRouter` implements the same interface over OSRM's `/table` and `/route` services. `get_router()` caches the router and reloads it when the graph file changes. |
| `services/coverage.py` | Picks qualifying hospitals, computes the fastest hospital for every segment, assigns colour bands, stores results, summarises by district and road, joins consecutive red segments into ranked gap stretches, and runs what-if scenarios. |
| `services/dispatch.py` | Times from the crash point to every emergency-capable hospital, filters by severity level, scores, returns the top 3 with route geometry, detects golden-hour gaps and a stabilise-first option, and logs the result. |
| `services/levels.py` | Capability level rules (L1/L2/L3) and severity → required level. |
| `services/hospitals_io.py` | CSV import with row-level validation and upsert (by id, or by same name within 150 m), CSV export and template, and OSM hospital import. |
| `services/districts.py` | Loads district polygons; point-in-polygon lookup with a Shapely STRtree. |

## Routing algorithm (built-in engine)

- **Graph:** nodes are junctions; each directed edge is one piece of road between junctions, weighted by travel time in seconds. Parallel edges keep only the fastest.
- **Snapping:** a point snaps to the nearest road *vertex* (geometry densified to ≤ 200 m, so the error is ≤ ~100 m) on the main connected component. The result is the piece, the distance along it, and the straight-line hop (`access_km`, timed at `ACCESS_SPEED_KMH`). Points beyond `SNAP_MAX_KM` are rejected.
- **Partial pieces:** from a snapped point, the engine can drive to the piece's start or end junction, depending on one-way rules, for a fraction of the piece time. If the origin and target lie on the same piece, the direct along-road time is also considered.
- **Dispatch (one origin → many hospitals):** add a virtual origin node linked to the reachable junctions with their partial times, then run Dijkstra from it (with a 4-hour limit). Routes are rebuilt from the predecessor array plus the partial-piece geometry at both ends.
- **Coverage (many segments → nearest hospital):** reverse the graph and add one virtual node per hospital, linked to the junctions from which that hospital can be reached (partial time + hospital access time). A single multi-source Dijkstra (`min_only=True`) gives every junction its fastest hospital and time. Each segment midpoint then adds its own partial time to its piece's ends.
- **Calibration:** all raw times are multiplied by the speed factor before banding and scoring.

Measured scale (synthetic network, 90,000 junctions, 358,800 edges, 20,009 segments, 400 hospitals): import 3.8 s, coverage run 1.2 s, dispatch ≈ 20 ms, what-if 0.4 s, peak memory ≈ 400 MB (`backend/scripts/benchmark.py`). Real OSM data has more geometry vertices per road, so expect higher memory.

## Data model

```
users(id, email UNIQUE, full_name, password_hash, role CHECK IN (admin, dispatcher, planner), is_active, created_at)
districts(id, name UNIQUE, geometry JSON)
hospitals(id, name, address, district, phone, lat, lon, emergency_24x7, has_ct, has_xray, general_surgery,
          neurosurgery, orthopaedics, scheme_designated CHECK yes/no/unknown, data_confidence CHECK verified/unverified/low,
          source, osm_id UNIQUE, notes, is_active, last_verified_at, created_at, updated_at)
scoring_config(id = 1 CHECK, speed_factor, non_designated_penalty_min, low_confidence_penalty_min,
               golden_hour_min, green_max_min, coverage_level, coverage_requires_designation, updated_at)
road_segments(id, way_id BIGINT, seq, UNIQUE(way_id, seq), road_ref, road_name, road_class, district,
              length_km, mid_lat, mid_lon, coords JSON)
coverage_runs(id, status CHECK, params JSON, summary JSON, error, started_at, finished_at, created_by_id → users SET NULL)
coverage_results(id, run_id → coverage_runs CASCADE, segment_id → road_segments CASCADE,
                 hospital_id → hospitals SET NULL, minutes, band CHECK, UNIQUE(run_id, segment_id))
dispatch_logs(id, user_id → users SET NULL, lat, lon, severity, recommended_hospital_id → hospitals SET NULL,
              eta_min, golden_hour_gap, result JSON, created_at)
```
A run stores the parameters it used, so old results stay interpretable after settings change. The what-if planner only reuses a stored run when its parameters match the current settings; otherwise it recomputes the baseline.

## Request flow examples

- **Coverage run:** `POST /api/coverage/runs` (admin) → creates a `pending` run → a background task computes it with its own DB session → status `completed` or `failed` (with the error saved). The UI polls `GET /api/coverage/runs/{id}`. Only one run can be pending or running at a time (`409` otherwise).
- **Dispatch:** `POST /api/dispatch` → validate → router → score → top 3 with routes → log → JSON. Routing problems return `503`; an off-network point or no reachable hospital returns `422` with a plain-language message.

## Security

- Passwords hashed with bcrypt; JWT (HS256) bearer tokens with expiry; `SECRET_KEY` from the environment, and production refuses the default.
- Role checks on every endpoint (`require_roles`). Deactivated users' tokens stop working immediately (the user is loaded on every request).
- Failed logins are rate-limited per IP + email (default 10 per 5 minutes).
- The last active admin cannot be demoted, deactivated or deleted; admins cannot delete themselves.
- Input validation with Pydantic (ranges, enums, lengths); CSV uploads are capped at 5 MB and must be UTF-8.
- SQL goes through SQLAlchemy only (parameterised). Map popup text is HTML-escaped. Security headers are set (`nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`).
- Unhandled errors return a generic 500 and are logged server-side; internals are not leaked.
- The static file handler only serves files inside the build folder (path traversal check).
- Container runs as a non-root user.

## Error handling

- Validation errors → `422` with `detail` as a readable sentence plus a per-field `errors` list.
- Domain errors → `400`/`404`/`409`/`422` with a specific `detail`.
- Routing unavailable (no graph imported, OSRM down) → `503` with instructions.
- Frontend: every request shows loading and error states; a `401` clears the session and returns to login.
