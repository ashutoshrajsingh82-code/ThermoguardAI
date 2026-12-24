# ThermoGuard AI — Phase 2.2 Real-Data-Only Operational Hardening

**Status:** Implementation complete; validation is partial because the focused TestClient suite stalled in this managed environment and browser E2E could not be run against a reachable application.

## Audit findings

- **System overview:** plant thermal supply, recoverable heat, demand and observed reduction are returned as unavailable. The only numerical observations are source-identified historical public dataset records; they carry `REAL_MEASURED` provenance, units, timestamps, hashes and `HISTORICAL_STATIC_SOURCE_NOT_LIVE` freshness. No synthetic scenario KPIs are returned.
- **SteamGuard:** completed and uncompleted boiler variants remain separate. Event APIs are `CANDIDATES_ONLY`; the UI describes candidate event rows and heuristic flags, not confirmed failures or calibrated probabilities. The selected source and signal identity are checked against provenance and summary counts.
- **ThermoSync and optimisation:** operational routes expose measured-readiness gaps and empty measured inventories/allocations. Scenario-derived recovery or savings values are not returned through operational endpoints. The measured solve remains gated on verified inputs.
- **Forecasting and models:** Phase 7 demand status is `INSUFFICIENT_VERIFIED_TARGET` and its forecast arrays are empty. OpenML boiler steam-output and UCI electricity models remain separately identified one-step historical source models. The LBNL simulated benchmark models are excluded from the operational registry and inference.
- **Digital Twin:** the current telemetry registry resolves historical public OpenML source-role records. The records are measured for that dataset, but they do not identify or represent a connected customer plant. The previous label and view could be read as plant telemetry despite the historical/no-live disclaimer.
- **Performance:** Phase 16 values are returned by the historical benchmark endpoint. Live runtime contains worker-local cache counters; unsupported live API latency and process memory are `UNAVAILABLE` with null values.
- **Capability matrix:** simulated-only status values are retained as capability/provenance metadata for explicitly synthetic research scenarios. They are not operational values; Overview uses measured-readiness endpoints for ThermoSync and optimisation.

## Changes made

- `backend/app/modules/digital_twin/measured_telemetry.py` now identifies the scope as `HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS` and sets `plant_telemetry` to false.
- `backend/app/api/phase9.py` names the available response `MEASURED_HISTORICAL_SOURCE_RECORDS` and includes an explicit message that records are not connected customer-plant telemetry.
- `frontend/src/App.tsx` clarifies that Digital Twin and SteamGuard records are historical public dataset data, not this plant. Twin rows are displayed only when the expected historical scope, provenance and non-plant flags are present. Layout, CSS, navigation and component styling were not changed.
- `frontend/src/realDataPolicy.js`, `frontend/src/realDataPolicy.d.ts`, and `frontend/tests/real-data-policy.test.mjs` add and test the explicit historical-source scope gate.
- `tests/test_measured_digital_twin.py` and `tests/test_real_data_api_isolation.py` assert source scope and synthetic-output isolation, including empty plant-demand predictions.
- `frontend/tests/dashboard.e2e.mjs` asserts the Digital Twin scope text if browser E2E is run in a reachable environment.
- `API_DOCUMENTATION.md` documents the scope contract and operational model boundaries.
- This report records the audit and validation status.

No raw data, processed data, model artifacts, database data, capability matrix, Docker configuration or CSS files were changed.

## Validation

- Backend focused direct tests using `.venv\Scripts\python.exe`: **28 passed** across measured Digital Twin, real-data API isolation, overview, measured ThermoSync/optimisation readiness, ML registry and direct performance runtime tests.
- A broader focused pytest command including `tests/test_model_development_api.py` and `tests/test_performance_api.py` did not finish. It emitted progress and then stalled; it was interrupted. Both files create FastAPI `TestClient` instances in `setUpClass`, matching the previously documented environment stall. No pass is claimed for that run.
- Frontend `npm test`: **16 passed, 0 failed**.
- Frontend `npm run build`: **passed** (`tsc -b` and Vite production build).
- Browser E2E: **not run in this validation**. The prior managed-environment validation recorded loopback network denial and Docker Engine pipe denial, so the actual served UI and request flow could not be established here.
- No frontend CSS or layout source changed. Production build output retained the existing stylesheet and lazy chart structure.

## Remaining blockers and limits

- A reachable browser/API environment is still needed to freshly execute dashboard E2E and verify all rendered states against the actual serving API.
- TestClient-backed model/performance HTTP tests need a working environment or a separately approved ASGI test transport strategy; direct route tests cover the changed contracts but do not replace those stalled HTTP tests.
- No current plant telemetry, verified measured heat-source/load pair, or verified plant-demand target exists. Therefore measured plant heat recovery, plant-demand forecasting and real measured optimisation remain unavailable.
- Source-specific historical OpenML/UCI predictions are not plant demand. Scientific Data SteamGuard flags remain advisory candidates, and the OpenML registry roles remain historical public-dataset roles.

The repository is **not fully browser/API validated in this environment**. The source-level real-data-only gates and focused direct/frontend checks pass; the limitations above remain open.
