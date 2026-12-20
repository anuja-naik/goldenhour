# GoldenHour — Road-Crash Emergency Response & Healthcare Accessibility

**Road Safety Hackathon 2027 · Team WattIfWeWin · Theme: Emergency Care that Saves Crash Victims**

**Goal:** Help dispatch teams choose reachable, appropriately equipped hospitals and help health planners identify highway stretches where estimated travel to emergency care exceeds 60 minutes.

[Quick start](#quick-start-5-minutes-demo-data) · [Architecture](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Testing](docs/TESTING.md) · [Hackathon evaluation guide](docs/HACKATHON_SUBMISSION.md) · [Idea description](docs/IDEA_DESCRIPTION.md)

> **Prototype / decision support — not an emergency dispatch service.** GoldenHour does not detect crashes, summon ambulances, track vehicles, check live beds, predict survival or provide medically validated triage. In an actual emergency in India, contact the appropriate emergency service (112). Do not make care decisions solely from this prototype.

## At a glance

| Feature | What reviewers can verify |
|---|---|
| **Dispatch assistant** | Enter/click a crash location, select injury severity, compare up to 3 ranked hospital options with road-following routes |
| **Coverage map** | Categorise highway segments by estimated travel time to a qualifying hospital: ≤30, 30–60, >60 minutes or unreachable |
| **Golden-hour gap ranking** | Identify and inspect continuous road stretches beyond the threshold |
| **What-if planner** | Simulate up to 5 hypothetical trauma-centre sites and quantify changed coverage |
| **Hospital registry** | Manage capability flags, L1/L2/L3 levels, data confidence and CSV/OSM imports |
| **Role-based access** | Administrator, dispatcher and planner roles |

### Maharashtra demonstration snapshot — 20 December 2026

The presentation and recorded demo use an imported Maharashtra OpenStreetMap road graph and **L3 (24×7 emergency-care) coverage**, not verified L1 trauma coverage. These figures are *outputs from the described dataset and configuration*, **not independently validated healthcare-access or mortality statistics**.

| Prototype output | Recorded value |
|---|---:|
| Analysed highway network | ≈53,235 km / 65,227 sampled segments |
| Highway estimated within 60 minutes of L3 care | 47% |
| Highway estimated beyond 60 minutes | ≈28,203 km |
| Median modelled time to qualifying care | 58 min |
| OSM hospitals imported / tagged 24×7 emergency | 13,472 / 298 |
| Hypothetical new centre near 20.05°N, 76.45°E | Coverage 47% → 47.8% in one recorded scenario |

**Interpretation matters:** hospital details are unverified, 24×7 tags are incomplete, no L1 trauma hospitals were verified in this import, road times use assumed speed classes ×1.3, and district boundaries were not loaded. **Do not interpret 47% as Maharashtra's true emergency-care coverage.** The fictional sample dataset is included in the repository for a repeatable offline evaluation; the large Maharashtra OSM extracts and generated road graph must be imported separately.

### Reviewer path

1. Follow the local [quick start](#quick-start-5-minutes-demo-data) to build the frontend, start the backend and seed **fictional** sample data.
2. Sign in as the admin user created during setup. Explore **Coverage map → Golden-hour gaps → Dispatch → Hospitals → What-if planner**.
3. Read [HACKATHON_SUBMISSION.md](docs/HACKATHON_SUBMISSION.md) for evidence, evaluation context, honest limitations and how the optional pitch/demo deliverables relate to this repository.
4. To reproduce the *Maharashtra* case, supply the required OSM extract and hospital records, follow [real-data import](#using-real-data-for-a-state) and recompute coverage; this is a separate, data-intensive path.

---

## Screenshots (fictional sample dataset)

| Coverage | Dispatch | What-if |
|---|---|---|
| ![Coverage](docs/screenshots/coverage.png) | ![Dispatch](docs/screenshots/dispatch.png) | ![What-if](docs/screenshots/what_if.png) |

Screenshots bundled here use sample data. They are not the same as the Maharashtra results in the pitch.

---

## Quick start (5 minutes, demo data)

Requirements: **Python 3.11+**, **Node.js 18+** (for the frontend build). No database server is needed: the quick start uses SQLite.

```bash
# 1. Backend
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example ../.env                              # then edit: set SECRET_KEY, and for the quick start:
#    DATABASE_URL=sqlite:///./data/goldenhour.db
python -m app.cli init-db                               # create tables
python -m app.cli create-user --email admin@example.org --password 'ChooseAStrongOne1' --role admin
python -m app.cli seed-demo                             # load the FICTIONAL demo region + run coverage

# 2. Frontend (build once; the backend serves it)
cd ../frontend
npm ci
npm run build

# 3. Run
cd ../backend
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000** and sign in. More users (dispatchers, planners) can be added on the **Users** page.

**Developing the frontend with hot reload:** run `uvicorn app.main:app --reload --port 8000` in one terminal and `npm run dev` in `frontend/` in another, then open http://localhost:5173 (API calls are proxied to port 8000).

### Roles
| Role | Can do |
|---|---|
| **admin** | Everything: hospitals (add/edit/delete/import), users, settings, coverage runs, dispatch, what-if |
| **dispatcher** | Dispatch assistant and history; view coverage, gaps, hospitals |
| **planner** | View coverage, gaps, hospitals; use the what-if planner |

---

## Using real data for a state

All inputs are open data. Default state: Maharashtra, but any region works.

### 1. Roads (OpenStreetMap)
Download an OpenStreetMap extract (`.osm.pbf`). Geofabrik publishes India by zone, for example the **Western Zone** (which includes Maharashtra): <https://download.geofabrik.de/asia/india.html>. To cut a single state out of a zone you can use `osmium extract` with a boundary polygon (optional).

```bash
python -m app.cli import-roads /path/to/western-zone-latest.osm.pbf
```
- `--detail main` (default) routes on motorway → tertiary roads; `--detail full` adds local roads (slower, more memory).
- `--coverage-classes motorway,trunk,primary` (default) chooses which roads are sampled for the coverage map (national highways are mostly `trunk`/`motorway`, state highways mostly `primary` in OSM).
- Importing roads **deletes old coverage runs** (they refer to the old segments).

### 2. District boundaries (optional, for per-district statistics)
Any GeoJSON file with `Polygon`/`MultiPolygon` features and a district-name property works, e.g. district boundaries from the [Survey of India / data.gov.in](https://data.gov.in) or community datasets. Check the licence of the file you use.
```bash
python -m app.cli import-districts districts.geojson --name-field district
```

### 3. Hospitals
The best source is your state's health department list of hospitals and trauma centres, plus the list of hospitals designated under the **Cashless Treatment of Road Accident Victims Scheme, 2025** (published by the National Health Authority and the state health agencies).

- **CSV** (recommended): fill in `sample_data/hospitals_template.csv` (columns: name, lat, lon, capabilities as yes/no, `scheme_designated` yes/no/unknown, `data_confidence` verified/unverified/low, …) and import it from the **Hospitals** page or with:
  ```bash
  python -m app.cli import-hospitals --csv hospitals.csv
  ```
- **OpenStreetMap hospitals** (a starting list): `python -m app.cli import-hospitals --osm region.osm.pbf`. Their capabilities are unknown, so they come in as *low confidence*; verify and update them.

### 4. Calibrate and compute
1. **Calibrate speeds.** Compare GoldenHour's dispatch times with real drive times for 20–30 routes and set the **speed calibration factor** on the Settings page (typically 1.2–1.4).
2. Run coverage: **Settings → Run coverage now**, or `python -m app.cli run-coverage`.

---

## Configuration

All settings are environment variables, read from `.env` (see [`.env.example`](.env.example)).

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | SQLite file in `data/` | `postgresql+psycopg://user:pass@host:5432/db` recommended |
| `SECRET_KEY` | *(insecure dev value)* | Signs login tokens. **Required** when `ENV=production` |
| `ENV` | `development` | `production` refuses to start without a real `SECRET_KEY` |
| `ACCESS_TOKEN_MINUTES` | `480` | Session length |
| `CORS_ORIGINS` | `http://localhost:5173` | Only needed if the frontend is on another origin |
| `DATA_DIR` | `./data` | Road graph file and demo files |
| `ROUTER` | `builtin` | `builtin` (no extra service) or `osrm` |
| `OSRM_URL` | – | e.g. `http://osrm:5000` when `ROUTER=osrm` |
| `SNAP_MAX_KM` | `15` | Points further than this from any road are rejected |
| `ACCESS_SPEED_KMH` | `20` | Speed assumed for the off-road hop to the nearest road |
| `VITE_TILE_URL` | OSM tile server | Map tiles (build time). Use your own tile provider in production |

Scoring settings (speed factor, penalties, thresholds, coverage level) are stored in the database and edited on the **Settings** page.

---

## Running with PostgreSQL

```bash
createuser goldenhour -P && createdb goldenhour -O goldenhour
# .env: DATABASE_URL=postgresql+psycopg://goldenhour:<password>@localhost:5432/goldenhour
python -m app.cli init-db
```
No PostGIS extension is needed.

---

## Deployment with Docker

```bash
cp .env.example .env        # set POSTGRES_PASSWORD, SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD, ENV=production
docker compose up -d --build
docker compose exec app python -m app.cli create-user            # uses ADMIN_EMAIL / ADMIN_PASSWORD
# put data files in ./osm (mounted read-only at /osm), then:
docker compose exec app python -m app.cli import-roads /osm/region.osm.pbf
docker compose exec app python -m app.cli import-hospitals --csv /osm/hospitals.csv
docker compose exec app python -m app.cli run-coverage
```
The app listens on port 8000 and applies database migrations on start. In production, put it behind a reverse proxy with HTTPS (nginx, Caddy, or a cloud load balancer), and use a tile provider whose usage policy allows your traffic.

**Optional OSRM routing** (for very large regions or turn-level accuracy):
```bash
mkdir -p osm/osrm && cp region.osm.pbf osm/osrm/region.osm.pbf
docker run --rm -v "$PWD/osm/osrm:/data" ghcr.io/project-osrm/osrm-backend:v5.27.1 osrm-extract -p /opt/car.lua /data/region.osm.pbf
docker run --rm -v "$PWD/osm/osrm:/data" ghcr.io/project-osrm/osrm-backend:v5.27.1 osrm-partition /data/region.osrm
docker run --rm -v "$PWD/osm/osrm:/data" ghcr.io/project-osrm/osrm-backend:v5.27.1 osrm-customize /data/region.osrm
# .env: ROUTER=osrm, OSRM_URL=http://osrm:5000
docker compose --profile osrm up -d
```
You still run `import-roads`, because GoldenHour needs it to build the highway segments sampled for coverage.

> The Dockerfile and docker-compose file were written for this project but **could not be run in the development environment** (no Docker daemon was available). Everything they run (migrations, the CLI, uvicorn serving the built frontend) was tested directly. See [docs/TESTING.md](docs/TESTING.md).

---

## Testing

```bash
# Backend unit + API tests (SQLite by default)
cd backend && pip install -r requirements-dev.txt && pytest
# Same tests on PostgreSQL
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/goldenhour_test pytest

# Frontend type check + unit tests
cd frontend && npm run build && npm test

# End-to-end browser test (needs a running server with the demo data and the 3 test users in the script header)
python -m playwright install chromium
python e2e/run_e2e.py http://127.0.0.1:8000

# Scale benchmark (synthetic 90,000-junction network)
python backend/scripts/benchmark.py
```

---

## Project structure

```
goldenhour/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, middleware, error handlers, serves the built frontend
│   │   ├── config.py            Settings from environment variables
│   │   ├── db.py, models.py     SQLAlchemy engine and tables
│   │   ├── schemas.py           Request/response validation (Pydantic)
│   │   ├── security.py, deps.py Password hashing, JWT, login rate limiting, role checks
│   │   ├── cli.py               init-db, create-user, import-*, run-coverage, seed-demo
│   │   ├── demo.py              Fictional demo region generator
│   │   ├── api/                 auth, users, hospitals, analysis (coverage, gaps, what-if, dispatch, config)
│   │   ├── routing/             osm_import.py (OSM → graph), engine.py (built-in router + OSRM client)
│   │   └── services/            levels, coverage, dispatch, hospitals_io, districts, network
│   ├── alembic/                 Database migrations
│   ├── scripts/benchmark.py     Scale benchmark
│   └── tests/                   pytest suite
├── frontend/
│   └── src/
│       ├── api/                 Typed API client
│       ├── components/          Layout, map wrapper, shared UI
│       └── pages/               Coverage, Gaps, Dispatch, Hospitals, Settings, Users, Login
├── e2e/run_e2e.py               Playwright end-to-end test
├── docs/                        Architecture, API, test report, OpenAPI spec
├── sample_data/                 Hospital CSV template and the fictional demo hospital list
├── Dockerfile, docker-compose.yml, .env.example
```

---

## How it works

**Hospital capability levels** (from the project brief):

| Level | Criteria | Used for |
|---|---|---|
| L1 Trauma | 24x7 emergency + CT scan + general surgery + (neurosurgery or orthopaedics) | Critical injuries |
| L2 Emergency | 24x7 emergency + X-ray + general surgery | Serious injuries |
| L3 Stabilise | Any 24x7 emergency care | Minor injuries, or stabilising when no L1/L2 is reachable in time |

**Dispatch score** (lowest wins; weights are editable):
`score = travel_minutes × speed_factor + 15 (if not confirmed scheme-designated) + 10 (if low data confidence)`

**Coverage** = share of sampled highway length whose travel time to a qualifying hospital is within the golden-hour threshold (default 60 min, to an L1 hospital).

**Routing.** The built-in engine turns OpenStreetMap roads into a compact graph whose nodes are road junctions, with the road shape stored for drawing. A point is snapped onto the nearest piece of road (not just the nearest junction), and travel time along that partial stretch is counted. Coverage runs one multi-source shortest-path search on the reversed graph, so each road point learns its fastest hospital in a single pass. Details are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Known limitations

- **Travel times are modelled, not measured.** They use typical speeds per road class, scaled by your calibration factor. There is no live traffic or time-of-day variation.
- **No ambulance-base data.** Coverage measures *crash site → hospital*. If you have ambulance base locations, the full chain (base → scene → hospital) is a natural extension.
- **Divided highways** mapped as two one-way roads in OSM are sampled twice, which slightly over-weights them in length percentages.
- **Turn restrictions** are not modelled by the built-in router (OSRM does model them).
- **Hospital data quality** is the main risk. The app makes confidence visible, but it cannot verify facilities itself.
- The login rate limiter is in memory (per server process). For multiple server instances, add a shared limiter (for example at the reverse proxy).
