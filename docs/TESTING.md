# GoldenHour test report

Date: 12 December 2026 · Environment: Linux, Python 3.13, Node 22, PostgreSQL 16, Google Chrome (headless, via Playwright).

## Summary

| Suite | What it covers | Result |
|---|---|---|
| Backend unit + API tests on **SQLite** (`pytest`) | Routing engine, OSM import, levels, CSV import, auth and roles, hospitals, coverage, gaps, what-if, settings, dispatch, OSRM client | **48 / 48 passed** |
| Same suite on **PostgreSQL 16** (`TEST_DATABASE_URL=…`) | Same, plus real Alembic migrations on Postgres | **48 / 48 passed** |
| Clean install check | Fresh virtualenv from `requirements-dev.txt`, then the full suite | **48 / 48 passed** |
| Frontend type check + build (`tsc -b && vite build`) | Strict TypeScript across all pages | **Passed** |
| Frontend unit tests (`vitest`) | Formatting helpers, HTML escaping of popup text | **3 / 3 passed** |
| End-to-end browser test (`e2e/run_e2e.py`) | 18 user workflows across all 3 roles, desktop and mobile, against the running app on PostgreSQL | **18 / 18 passed, 0 browser errors** |
| README quick start | Followed step by step in a clean copy (SQLite) | **Worked as written** |
| Lint (`ruff`: pyflakes + bugbear) | Backend | **Clean** |

## End-to-end workflows checked in the browser

1. Login rejects a wrong password with a clear message
2. Admin logs in and lands on the coverage map; demo-data banner shown
3. Coverage statistics, district/highway tables and the map render
4. Clicking the map opens segment / hospital popups
5. Band filters and the hospital-marker toggle work
6. What-if planner: place two sites, compute impact, see the improvement (blue segments)
7. Gaps page ranks stretches; selecting one shows details and zooms the map
8. Dispatch from typed coordinates: 3 L1 hospitals ranked, nearest-facility explanation shown, selecting another card switches the route, history updates
9. Dispatch flags a golden-hour gap and offers a stabilise-first hospital; map clicks set the location
10. Dispatch shows a plain error for a point far from any road
11. Hospital add (including the missing-location validation), edit (level changes L1 → L2 when CT is removed), delete
12. Hospital filters and CSV import, with per-row errors reported (line numbers)
13. Settings save; invalid settings rejected with a message; coverage run started and completed from the UI
14. Users: create, change role, deactivate, delete; demoting the last admin is refused
15. Dispatcher: lands on Dispatch, no Users menu, `/users` blocked, no hospital editing, no what-if
16. Planner: what-if available, no Dispatch, settings read-only
17. Session survives a page reload; an invalid token sends the user back to login
18. Mobile (390 × 844): menu, dispatch and coverage usable with no horizontal overflow

Screenshots of these runs are in `docs/screenshots/`.

## Defects found during testing and fixed

| # | Defect | Found by | Fix |
|---|---|---|---|
| 1 | 272 km of demo highway showed "no route": points snapped only to junctions, which can be 40+ km apart on rural highways | First data-pipeline run | Points now snap onto the road itself, with partial travel time along the piece of road |
| 2 | Snap fields passed in the wrong order → crash during coverage | Same run | Keyword arguments |
| 3 | `seed-demo` printed success even when the coverage run failed | Same run | Checks the run status and exits with an error |
| 4 | Snapping error of up to ~1 km on long straight roads with few OSM vertices | Routing unit test | Road geometry densified to ≤ 200 m steps |
| 5 | Strict email validation rejected internal domains such as `name@hospital.local`, which locked out the CLI-created admin | Test setup | Lenient format check |
| 6 | What-if compared against a stored run made with *different* settings, showing a false drop in coverage | API test | Baseline is recomputed unless the stored run's settings match |
| 7 | What-if: two quick map clicks could overwrite each other (stale state) | Browser test | Functional state update |
| 8 | Leaflet error when leaving a page during a zoom animation | Browser console | Non-animated fit-to-bounds |
| 9 | After signing out, the next user was sent to the previous user's page even if their role could not open it | Browser test | Role-aware redirect after login |
| 10 | Clicking a highway line in planner mode opened a popup instead of placing a site | Browser test | Highway lines are not clickable in planner mode |
| 11 | What-if silently ignored sites far from any road | Screenshot review | API returns `unusable_sites`; UI warns |
| 12 | Mobile: top bar wider than the screen pushed the page sideways; dispatch map sized before layout | Screenshot review | Grid `minmax(0, 1fr)`, compact top bar, `invalidateSize()` before fitting |

## Performance (synthetic state-scale network)

`python backend/scripts/benchmark.py`: grid network with 90,000 junctions, 358,800 directed links, 20,009 one-km highway segments, 400 hospitals, SQLite:

| Operation | Time |
|---|---|
| Road import (OSM XML → graph + segments) | 3.8 s |
| Full coverage run | 1.2 s |
| Dispatch (one crash, all hospitals, routes for top 3) | ≈ 20 ms median |
| Segments GeoJSON (20,009 features) | 0.3 s |
| Gap ranking | 0.3 s |
| What-if (one site) | 0.4 s |
| Peak memory | ≈ 400 MB |

Real OSM extracts have more vertices per road than this grid, so expect import time and memory to be higher. A full Maharashtra extract has **not** been tested (see below).

## Not tested here, and why

| Item | Reason | How to test |
|---|---|---|
| **Real OpenStreetMap data** (e.g. Geofabrik Western Zone) | The development environment could not reach OSM download servers | `python -m app.cli import-roads western-zone-latest.osm.pbf`, then `run-coverage`; check a few dispatch times against real drive times |
| **Docker image and docker-compose** | No Docker daemon available | `docker compose up -d --build`, then the steps in the README |
| **Live OSRM server** | Not available | The OSRM client is unit-tested against a mocked server (response parsing, batching, error handling). Run `--profile osrm` and set `ROUTER=osrm` |
| **Map tiles** | Tile server blocked in the environment (map backgrounds appear grey in screenshots) | Open the app on a normal network |
| **Browsers other than Chrome** | Only Chrome available | Check Firefox and Safari manually |

## How to re-run

```bash
cd backend && pytest                                  # SQLite
TEST_DATABASE_URL=postgresql+psycopg://u:p@localhost/goldenhour_test pytest
cd ../frontend && npm run build && npm test
python e2e/run_e2e.py http://127.0.0.1:8000           # needs the demo data and test users (see script header)
```
