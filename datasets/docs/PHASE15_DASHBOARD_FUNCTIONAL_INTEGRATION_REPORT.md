# Phase 15 — Dashboard Functional Integration Report

**Status: implementation complete; validation incomplete.** The dashboard integrations are implemented while CSS/theme files remain untouched. The full screenshot comparison and in-process API test suite could not be completed in this environment, so this report does not claim Phase 15 acceptance is fully verified.

## Implemented page integrations

- **Overview:** combines the existing synthetic optimization scenario view with live API health, audited dataset count, Phase 14 trained-model status, capability-ready count and latest stored OpenML/UCI observations. Synthetic scenario KPIs retain their synthetic labels; no facility-wide measured KPI was added.
- **SteamGuard:** retains completed/uncompleted variant selection; requests up to 1,000 report events, adds signal/from/to filters and expandable evidence details, and plots a bounded, checksum-verified OpenML steam-output source history. The chart is explicitly identified as a separately mapped OpenML source variable and does not imply alignment to Phase 5 numbered tags.
- **ThermoSync:** source and load selectors now drive pair compatibility details from the existing synthetic reports. Reported temperatures, capacities, approach and schedules remain synthetic/assumed; no measured recovery is claimed.
- **Forecasting:** keeps the Phase 7 `INSUFFICIENT_VERIFIED_TARGET` page gate and adds distinct OpenML steam-output-flow and UCI electricity model cards. Each shows target meaning, unit, dataset, cadence, model/version, latest one-step prediction, bounded historical test predictions, test metrics, baseline metrics and limitations. These do not represent plant demand. No LBNL classifier is displayed as a real-plant forecast.
- **Optimisation:** a scenario selection now fetches the corresponding allocation endpoint rather than treating a comparison row as an allocation. The page displays schedule, constraint validation and energy-balance fields. Validated what-if controls invoke the existing optimizer through the new read-only synthetic endpoint.
- **Data Quality:** adds dataset and verified-variable selectors with a bounded historical series, source metadata/timestamp/unit and sample rows. The evidence capability matrix is shown alongside the existing catalogue and checksum cards.
- **Copilot:** uses the shared API client and existing response/error presentation. Its report-grounded backend now handles Phase 14 model status and audited dataset catalogue questions. Existing synthetic numerical what-if remains supported.
- **Digital Twin:** remains a read-only state view and continues to identify synthetic values and non-real-time status.

## APIs connected or extended

Existing API connections retained: system overview, digital-twin state, SteamGuard anomaly/fault reports, ThermoSync inventories/compatibility/recovery, Phase 7 demand suitability, optimization comparisons/allocations, data quality, model status, model next-step inference and Copilot.

New routes:

- `GET /api/v1/data-integration/datasets/{dataset_id}/series/{field_name}/tail?limit=120` — bounded final page from a verified series, including original timestamps and source provenance.
- `GET /api/v1/models/forecast/{model_id}/evaluation?limit=96` — bounded tail of stored test predictions plus model identity, target, source, metrics and limitations (limit is 1–500).
- `POST /api/v1/optimisation/what-if` — validates the existing Phase 8 input schema and invokes the existing synthetic optimizer in memory; response is labeled `DIGITAL_TWIN_SYNTHETIC`.

GET calls are deduplicated while in flight and cached for five seconds. The refresh control invalidates that cache. POSTs bypass caching. Series and evaluation responses are bounded to avoid large dashboard payloads.

## Validation performed

- Frontend: `npm test` — **6 passed, 0 failed**.
- Frontend production: `npm run build` — **passed**. Vite emits a 277.88 kB initial JavaScript asset (85.99 kB gzip) and a separate 473.33 kB chart chunk (134.66 kB gzip), loaded through React lazy imports. CSS output remains 23.56 kB; no CSS source file was changed.
- Pure backend data integration tests: `.venv\Scripts\python.exe -m pytest -q tests/test_data_integration.py` — **8 passed**.
- API smoke checks against the running local Uvicorn server: model evaluation, historical series tail, model next-step inference, dataset catalogue, optimization scenario comparison, allocation schedule and synthetic what-if all returned **HTTP 200**. Single-request timings were 0.61 s for a three-row verified series tail, 0.029 s for the dataset catalogue, 0.047 s for UCI evaluation, 1.33 s for OpenML inference, and 0.008 s for synthetic what-if. These are local smoke timings, not load-test results.
- Integrity: compared every entry in the Phase 10 `preserved_sha256` map against its current file. **124/124 matched**, including **80 raw files**. No Phase 4–14 processed artifacts were regenerated.
- Copilot unit coverage: the Phase 13 capability/data integration tests pass after adding a package-import fallback for the test runner.

## Remaining verification blockers

- The FastAPI `TestClient` suites (`test_model_development_api.py` and `test_data_integration_api.py`) stalled without reporting their first case. They were interrupted after repeated waits. Direct local Uvicorn smoke requests to the same API routes completed successfully, but these pytest API suites are not reported as passing.
- Desktop/mobile before-and-after screenshots could not be compared. The available browser automation kernel failed to initialize in this session; a headless Edge attempt returned the static document without mounting the React root. The CSS files were not edited, but that is not a substitute for the requested screenshot comparison.
- The complete frontend interaction path was not exercised in a mounted browser. API and production-build checks pass, but UI click-through acceptance remains open.
- Existing Git state lists the project files as untracked, so a tracked Git baseline screenshot or `git diff` reference was unavailable. The current stylesheet files were left untouched.

## Files changed

- `frontend/src/App.tsx` — API-backed data and interactions in existing components.
- `frontend/src/api.js`, `frontend/src/api.d.ts` — caching, in-flight deduplication and forced refresh support.
- `frontend/src/charts.tsx` — historical and prediction line-chart renderers using the existing chart color/font/grid conventions.
- `frontend/tests/api.test.mjs` — cache and write request tests.
- `backend/app/api/data_integration.py`, `backend/app/modules/data_integration/service.py` — bounded tail endpoint support.
- `backend/app/api/model_development.py` — bounded model evaluation endpoint.
- `backend/app/api/phase9.py` — validated synthetic optimization what-if endpoint.
- `backend/app/modules/copilot/service.py` — dataset-catalogue and model-status answers with provenance/limitations.
- `tests/test_data_integration_api.py`, `tests/test_model_development_api.py` — endpoint contract tests.
- `API_DOCUMENTATION.md` — Phase 15 endpoint and client behavior addendum.

No `frontend/src/style.css`, `frontend/src/flow.css`, raw dataset, or Phase 4–14 processed output was modified.

## Final status

The functional integration work is present and the frontend build, frontend tests, pure data tests, live API smoke checks and protected-hash verification succeeded. Phase 15 remains **not fully validated** until the stalled in-process API tests and desktop/mobile browser interaction/screenshot comparison can be run successfully.
