# Road Safety Hackathon 2027 — Evaluation Guide

**Project:** GoldenHour — Intelligent Emergency Response & Healthcare Accessibility  
**Team:** WattIfWeWin  
**Selected theme:** Emergency Care that Saves Crash Victims  
**Repository:** https://github.com/anuja-naik/goldenhour

## How to evaluate

### Recommended quick demonstration (fictional data)

1. Follow the root [README quick start](../README.md#quick-start-5-minutes-demo-data).
2. Create a non-sensitive local admin account and run `python -m app.cli seed-demo` from `backend/`.
3. Open http://localhost:8000 and sign in.
4. Explore Coverage Map, Golden-hour Gaps, Dispatch Assistant, Hospital Register and the What-if Planner.
5. Confirm the administrator/dispatcher/planner permissions and inspect API docs at http://localhost:8000/docs.

The **included seed dataset is fictional**. It exists so a reviewer can reproduce the feature workflows without downloading multiple gigabytes of external data.

### Maharashtra presentation and video

The recorded demonstration and pitch use a **separately imported Maharashtra OSM dataset**. Presentation outputs are not generated merely by starting the fictional sample. To reproduce those figures, follow the root README's **Using real data for a state** instructions, import the correct geographically scoped extract and hospital metadata, set coverage to L3 and recompute. Differences in source versions and facility tagging may change the numbers.

The pitch (15 slides) and the narrated product demo (5 minutes 5 seconds) were supplied separately as deliverables. **The hackathon asks for a demonstration video of at most two minutes**; use a shortened cut for the Unstop link. Do **not** link the original 5:05 video as a compliant two-minute submission. External Drive links are not set here until publicly accessible links exist.

### Upload mapping (Unstop)

| Submission field | Deliverable |
|---|---|
| Short idea description | Export [IDEA_DESCRIPTION.md](IDEA_DESCRIPTION.md) to PDF or DOCX |
| Complete project repository | Upload an archive of the **entire GitHub repository** with README, not just the four-file patch ZIP |
| Demo video link | Google Drive viewer link to a **≤2:00** version |
| Project pitch | Uploaded GoldenHour PowerPoint/PDF, under 50 MB |

For the two Drive URLs, set link access so judges can open them without requesting permissions. The public GitHub repository URL is https://github.com/anuja-naik/goldenhour; follow Unstop's instruction if it explicitly requires a *Google Drive folder URL containing a ZIP* instead of the GitHub URL.

## Reproducibility and implementation status

The repository includes frontend and backend sources, dependency manifests, database migrations, sample data, unit/API tests, end-to-end test code and architecture/API/test documentation. The app was developed as a working prototype. The 20 December presentation reports:

- Backend: **75 passed** on SQLite and PostgreSQL 16.
- Frontend: type check, production build and **7 unit tests passed**.
- E2E: **18/18 browser workflows** with sample data.
- Road geometry: **0 off-road/water crossings in 286 routes** on a **Helsinki** OSM extract.
- Maharashtra: road import and a **65,227-segment** modelled coverage run.

**Evidence caveat:** those are historical reported results from the presentation, not a verified CI run of this submission branch. The Docker image was not executed in the documented test environment. Retest after merging changes and report any failures.

## Known limitations and ethical safeguards

- **No verified hospital capability inventory** for the Maharashtra example. Of 13,472 OSM hospital entries, 298 were tagged 24×7 emergency and none was verified as an L1 trauma centre. The published 47% figure reflects **L3-tagged emergency facilities only**; it is not actual clinical coverage.
- Modelled ETAs use road classification and a speed multiplier; **no live traffic, closures, ferries or ambulance base-to-scene travel**.
- No live bed availability, ambulance position, automatic crash detection or automatic alert to 112.
- District boundary data had not been imported for the presented Maharashtra run.
- Role permissions and basic authentication are in the app, but a responsible live deployment needs security and operational review.
- Tests on Helsinki geometry and fictional demo workflows are **not clinical field validation in Maharashtra**.

Use for **research and operational planning only**, with human review and verified local data. No mortality or real-world response-time improvement is claimed.

## Code-fix provenance

The team supplied a four-file fixes ZIP. This submission branch incorporates targeted changes to:
- limit long OSM phone tags to the hospital schema's 50-character field and add a regression test;
- display only emergency-level hospitals in the coverage overlay;
- avoid loading large real-data highway overlays on the dispatch map.

The supplied patch ZIP contains additional edits not automatically assumed to be integrated. Re-run tests after final integration and preserve upstream changes. Neither the ZIP of deliverables nor the small code-fixes ZIP alone is a complete repository archive.

## Source and asset credits

OpenStreetMap map and geographic data: © OpenStreetMap contributors; see https://www.openstreetmap.org/copyright. Geofabrik distributes OSM extracts (https://download.geofabrik.de/asia/india.html). Library and package licences follow their respective dependency files. The sample region is fictional. The video delivery notes describe application screencasts, generated narration, and an original synthesized music track.
