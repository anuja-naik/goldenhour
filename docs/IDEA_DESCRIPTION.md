# GoldenHour: Intelligent Emergency Response & Healthcare Accessibility

**Road Safety Hackathon 2027 | Team WattIfWeWin**  
**Theme:** Emergency Care that Saves Crash Victims  
**Target setting:** Road-crash emergencies on highways and rural/urban roads in Maharashtra, India, with a path to other states.

## 1. Problem and who it affects

Following a serious crash, dispatchers need to identify hospitals that are both reachable **by the road network** and appropriate for a patient's injury severity. Straight-line proximity can hide long road detours caused by waterways, mountain roads and one-way streets. Rural highway stretches may be far from emergency services. Health planners also lack a convenient segment-level view of where estimated travel exceeds the 60-minute planning threshold.

The intended beneficiaries are crash victims, ambulance/dispatch coordinators, emergency-care administrators and planners. This prototype focuses on **the trip from crash location to hospital**; it does not model crash detection or the ambulance's trip to the scene.

## 2. Proposed solution

**GoldenHour** combines road-network analysis, hospital-capability metadata and geographic visualisation in one web application:

1. **Severity-aware dispatch:** Enter a crash location, choose critical/serious/minor, snap to a road and compare up to three hospital recommendations. Road-following routes, estimated travel time, confidence and scheme designation inform ranking; if no suitable facility is reachable, the app signals a gap and may suggest stabilisation first.
2. **Coverage map:** Sample highways into approximately kilometre-scale segments and compute estimated time to qualifying emergency care. Segments are coloured green (≤30 min), amber (30–60 min), red (>60 min) or grey (no route).
3. **Golden-hour gap ranking:** Group adjacent underserved segments into ranked highway stretches.
4. **What-if trauma-centre planner:** Place up to five hypothetical sites, recompute modelled accessibility and compare scenarios without changing saved facilities.
5. **Hospital registry and role permissions:** Store six capability flags, inferred L1/L2/L3 levels, source/confidence indicators and user roles.

## 3. Novelty

GoldenHour brings **two linked workflows — crash-level hospital routing and network-wide facility-coverage planning — onto the same imported road graph**. It does not assume the nearest hospital is the best; suitability and data confidence are exposed. It also shows the impact of a proposed new emergency-care site as a measurable highway-coverage scenario rather than only a map pin.

## 4. Implementation and reproducibility

- **Frontend:** React 18, TypeScript, Leaflet and OpenStreetMap tiles.
- **Backend:** FastAPI, SQLAlchemy, SQLite for quick start / PostgreSQL 16 for deployment.
- **Routing:** OpenStreetMap road extraction, nearest-road snapping, SciPy Dijkstra on a directed graph; optional OSRM integration.
- **Deployment:** Python/Node local quick start and a Docker Compose configuration.
- **Repository:** https://github.com/anuja-naik/goldenhour

Reviewers can build the application and seed its clearly marked fictional sample dataset from the README. The Maharashtra case requires independently importing OSM roads and hospitals; the large source extracts and generated graph are not bundled in Git.

## 5. Demonstrated outputs — not health outcomes

On the **20 December 2026** Maharashtra demonstration dataset, the application reported **47%** of about **53,235 km** of sampled highway within 60 minutes of the **298 OSM hospitals tagged as offering 24×7 emergency care (L3)**, and about **28,203 km** beyond 60 minutes. One hypothetical additional trauma-centre site increased that modelled coverage to **47.8%** and improved approximately **414.5 km** of segments.

These are **modelled geographical-accessibility results**, not observed dispatch improvements, survival rates or validated trauma coverage. They do not show that 53% of Maharashtra's actual highways lack care; tagging is incomplete. No verified L1 trauma-centre dataset was available for the presented run.

## 6. Evidence and known limits

The 20 December 2026 presentation reports 75 backend tests, 7 frontend tests and 18 sample-data end-to-end workflows, plus routing geometry checks on a Helsinki OSM extract. These are **reported results of earlier tests**, not a new independent test run on this submission branch. Docker Compose was checked but the container image was not built in that test environment.

The present prototype does **not** incorporate live ambulance positions, live hospital bed capacity, traffic or emergency calls. District-level statistics require separately imported district boundaries. Travel times use road-class assumptions with a configurable factor (1.3 for the presented run), not measured ambulance journeys. OSM hospital capability information requires on-ground verification. Incidents at night, in rain, during closures or on missing roads can differ substantially from modelled estimates.

## 7. Feasibility and road-safety impact

The open-data architecture enables affordable pilots using existing road maps and verified hospital lists. A useful pilot would involve a state emergency-response partner, trauma clinicians and highway administrators to validate facilities, calibrate observed travel times and compare dispatcher decisions against established protocols.

**Intended impact:** reduce time lost choosing a clinically unsuitable or difficult-to-reach facility; help agencies identify where emergency-care investment would improve highway accessibility. No real-world reduction in response time, injury or mortality is claimed yet.

## 8. Scalability and roadmap

1. Verify hospital trauma capabilities and scheme-designation status with authorised sources.
2. Import district boundaries and complete district-level reporting.
3. Validate routing and ETA estimates on Maharashtra routes under varied traffic/weather conditions.
4. Add live ambulance/bed-status integrations with emergency-system permissions.
5. Extend road graph and facility coverage analyses to other Indian states.

**Safety note:** GoldenHour is a research prototype for planning and decision support, not a substitute for emergency services, clinician judgement or official dispatch protocols.

**Data credit:** Map and road data © OpenStreetMap contributors; extracted source data may be obtained from Geofabrik subject to the applicable licence and attribution requirements.
