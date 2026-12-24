# Phase 15.1 — Dashboard Integration Validation and Blocker Resolution

**Status: validation substantially completed; Phase 15 is not fully validated.** The real React application mounted and the browser integration suite passed. Two protected Phase 10 processed-file hashes do not match their recorded values, and a before/after visual comparison could not be performed because this workspace has no committed frontend baseline or saved pre-Phase 15 screenshots.

## Original blockers and root causes

### Backend TestClient stall

The stall was environmental. The captured stack was inside AnyIO's `run_blocking_portal`, where Windows' Proactor event loop was creating its local socketpair (`_make_self_pipe` / `_fallback_socketpair` / `accept`). The default sandbox blocks that local socket operation. There was no evidence of an application lifespan deadlock, database initialization stall, or test fixture hang. Running the same complete suite with the project's `.venv` interpreter and local socket access enabled completed normally. No timeout increase or test skip was used.

### React mount failure

Real Chrome initially received Vite `504 Outdated Optimize Dep` responses for React packages, leaving the root empty. The Vite dependency optimizer cache was stale after dependency changes. Restarting Vite with forced dependency optimization regenerated the cache and restored the real React mount. The application was not replaced by a mock page.

### Copilot what-if submit failure

Browser interaction testing found that the Copilot what-if form could not submit with its default 72% exchanger efficiency: its number input had `min=0`, `step=5`, so 72 was invalid under native HTML validation. Changed only that control's step to 1% and added an automated validity assertion. This is a functional correction with no CSS or layout change.

### Local Vite fallback origin

Port 5173 was occupied and Vite served on 5174. The API CORS policy originally did not accept that local fallback port. Added a localhost/127.0.0.1 Vite-port origin regex alongside the configured origins and added a test that accepts the local fallback while rejecting a non-local origin.

## Changes made

- `backend/app/main.py`: allow local Vite development ports through CORS.
- `tests/test_api_phase9.py`: test local fallback and reject non-local origin.
- `tests/test_model_development_api.py`: correct the what-if test URL to the implemented `/api/v1/optimisation/what-if` route.
- `frontend/src/App.tsx`: make the Copilot exchanger-efficiency default valid by changing its step from 5% to 1%; no styling changed.
- `frontend/tests/dashboard.e2e.mjs`: add a real-Chrome integration flow covering the dashboard pages, selectors, filters, charts/detail views, inference cards, scenario and what-if controls, Copilot, refresh, error monitoring, screenshots and mobile overflow.
- `frontend/package.json` / `frontend/package-lock.json`: add `playwright-core` and `test:browser` script.

No CSS, theme, stylesheet, raw dataset, Phase 4–14 output, or production API behavior was intentionally changed. Vite's optimizer cache was regenerated operationally for browser testing.

## Test results

| Check | Result |
|---|---|
| Complete backend suite, `.venv\Scripts\python.exe -m pytest -q tests` | **84 passed**, 0 failed, 8.19s; 2,003 deprecation warnings (1 Starlette/AnyIO portal warning and 2,002 NumPy/joblib shape warnings) |
| Frontend unit suite, `npm test` | **6 passed**, 0 failed |
| Real Chrome page and interaction suite, `npm run test:browser` | **1 suite passed**, 0 failed; 44.5s |
| Production build, `npm run build` | **Passed**; TypeScript and Vite build successful. Initial JS 277.88 kB (86.00 kB gzip); lazy chart chunk 473.33 kB (134.66 kB gzip) |
| Data/API integration contracts | Included in the passing backend suite; route/schema/validation tests passed. Browser exercised real local API calls for reports, model cards, allocations, optimization what-if and Copilot |

The browser run recorded no uncaught page errors or failed requests. Four health requests returned HTTP 503 because the configured database service is unavailable; that endpoint remains an accurately reported unhealthy dependency and the dashboard's file-backed reports continued to load. A favicon 404 is not an application/API failure.

## Browser interaction and screenshots

Actual headless Google Chrome mounted the React root and completed these page checks at 1440×1000:

1. **Overview:** initial reports and dashboard content rendered.
2. **SteamGuard:** switched completed/uncompleted data, selected a verified series, applied/cleared a date filter, inspected an event detail when present, and rendered its chart.
3. **ThermoSync:** changed source and load selectors and viewed the selected-pair assessment.
4. **Forecasting:** showed `INSUFFICIENT_VERIFIED_TARGET`, and loaded the separately labeled OpenML boiler-output and UCI electricity model cards. These are not represented as plant-demand forecasts.
5. **Optimisation:** changed scenario, viewed constraint validation, ran a DIGITAL_TWIN_SYNTHETIC what-if and checked the result.
6. **Data Quality:** changed dataset and verified-variable selectors and viewed the selected series information.
7. **Copilot:** submitted a report-grounded question and a synthetic numerical what-if through the backend.
8. **Digital Twin:** opened its state view and used Refresh reports.

At 390×844, the mobile Overview rendered with `scrollWidth=390`, so the test found no horizontal overflow. Screenshots for all seven requested dashboard pages, the digital twin, and mobile Overview are in `.phase15-validation/screenshots/`.

## Visual preservation

Current browser screenshots were captured. `frontend/src/style.css` and `frontend/src/flow.css` were not modified during this validation work. However, Git reports the project files as untracked and there is no commit history or pre-Phase 15 screenshot set in the workspace. Therefore, an identical-viewport before/after screenshot comparison cannot be made, and visual regression preservation is **not independently verified**. No claim of a completed visual comparison is made.

## Protected data integrity

The Phase 10 `preserved_sha256` map contains 124 entries. A post-validation SHA-256 comparison found **122/124 matched**. All **80/80 raw dataset files matched**. Two protected processed files differed from their recorded Phase 10 hashes:

- `data/processed/forecasting/data_suitability_assessment.json`
- `data/processed/forecasting/model_metadata.json`

These files were not regenerated or restored during this validation. The available evidence does not establish when the differences occurred, so they are reported as unresolved integrity mismatches. Other 122 protected entries, including all raw files, matched. No test in this run was configured to regenerate those pipeline artifacts.

## Remaining limitations and acceptance status

- **Not fully validated:** no historical visual baseline is available for the requested before/after comparison.
- **Not fully validated:** 2 of 124 protected processed-artifact hashes mismatch; both require investigation against the correct pre-validation copies before any restoration.
- Database-backed `/api/v1/health` reports 503 while the local database service is unavailable. File-backed dashboard and model reports still render; live database health is not demonstrated.
- Backend suite passes only when local Windows socket access is allowed; under the restrictive default sandbox, AnyIO's TestClient portal can stall before tests begin.
- The dashboard uses static audited reports and local model artifacts. It is not real-time plant monitoring, and no measured plant thermal-demand target is available.
- Metrics do not establish real industrial savings or fault-detection accuracy. Synthetic optimization and what-if results remain labeled synthetic.

The React mount, current page interactions, frontend tests/build and complete backend test suite pass. Because the visual comparison and two protected processed hashes remain unresolved, Phase 15 must remain **not fully validated** under the stated acceptance criteria.
