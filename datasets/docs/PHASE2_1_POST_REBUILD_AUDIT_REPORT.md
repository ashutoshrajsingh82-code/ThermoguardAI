# ThermoGuard AI — Focused Post-Rebuild Frontend/API Audit

**Date:** 2026-12-23 UTC
**Status:** **PASS_WITH_LIMITATIONS**

Frontend corrections and local test/build checks passed. The Docker-served app, browser network panel and container rebuild could not be accessed from this managed session, so the screenshot 404s cannot be attributed to a specific deployed backend image or route. Do not interpret this as Docker/browser validation.

## Findings and corrections

### System Overview readiness

The Overview had been reading `SIMULATED_DATA_ONLY` and its explanatory prose from the static dataset capability matrix for ThermoSync and Optimisation. That matrix records research/demo support and is not the measured operational readiness response. Overview now requests the measured-readiness contracts and uses only their measured states:

- `/api/v1/thermosync/measured-readiness`
- `/api/v1/optimisation/measured-readiness`

`INSUFFICIENT_REAL_DATA` is displayed when returned by the API. If an endpoint is unavailable or returns an unsupported status, Overview displays `MEASURED_READINESS_UNAVAILABLE`; it does not copy the static synthetic capability label into the operational status.

### Screenshot 404s

The checked frontend paths and current backend source contracts are:

| Screenshot page | Frontend request | Current source registration | Finding |
|---|---|---|---|
| ThermoSync | `GET /api/v1/thermosync/measured-readiness` | `backend/app/api/phase9.py` | Path is registered in this checkout. The screenshot’s 404 came from the running service, not a frontend/source path mismatch established here. |
| Digital Twin | `GET /api/v1/digital-twin/measured-state` | `backend/app/api/phase9.py` | Path is registered in this checkout. The screenshot’s 404 came from the running service, not a frontend/source path mismatch established here. |
| Demand Forecasting | Concurrent requests below | Registered in `phase9.py` and `model_development.py` | The screenshot only shows a shared generic error. It does not reveal which individual request returned 404. |

The forecasting request set at the screenshot’s default OpenML selection is:

- `GET /api/v1/forecasting?horizon_minutes=15`
- `GET /api/v1/models/status`
- `GET /api/v1/models/registry`
- `GET /api/v1/models/forecast/plant-thermal-demand/status`
- `GET /api/v1/models/forecast/openml_steam_output_flow_1step/evaluation?limit=120`
- `GET /api/v1/models/forecast/openml_steam_output_flow_1step/next?horizon_minutes=1`

Selecting UCI changes the last two model IDs and next-horizon value to `uci_electricity_usage_1step` and `15`. The local FastAPI route table registers all required path patterns. Compose Nginx proxies `/api/` to `api:8000/api/`, preserving these paths.

The screenshots show the deployed API returning 404 for Phase 2 measured endpoints while the source checkout has those routes. A stale API image or a different API target/version is the likely cause. This remains a diagnosis, not a confirmed root cause: the browser network log and deployed API route table were inaccessible. The previous generic `Request failed (404)` also did not retain the path. The frontend now renders a path-specific message such as `API endpoint unavailable (404): /api/v1/thermosync/measured-readiness. No values from this endpoint are displayed.` This will identify the route on the next reachable run and avoids synthetic fallback.

No backend route or Docker service was modified. Redirecting these pages to legacy synthetic endpoints would violate the measured-only policy, so no such fallback was added.

## SteamGuard counts and provenance

The screenshot uses the **uncompleted** variant. The counts trace to the following artifacts:

| Displayed value | Derived artifact | Summary and row-count check |
|---|---|---|
| 2,048 anomaly candidate events | `data/processed/steamguard/uncompleted_anomalies.jsonl` | `uncompleted_detection_summary.json` reports 2,048; JSONL has 2,048 rows. Split: 1,628 train, 420 test. |
| 10,073 sensor-fault candidate events | `data/processed/steamguard/uncompleted_sensor_faults.jsonl` | Summary reports 10,073; JSONL has 10,073 rows. Breakdown: 2,328 sudden-change, 4,902 gradual-drift, 2,813 stuck-sensor and 30 missing-reading candidates. |

These are detector event rows, **not unique sensors, equipment failures or confirmed faults**. The algorithm records past-only statistical deviations with a 60-sample history window, a minimum 30 prior samples and a 6.0 threshold; the saved summary records zero lookahead. Sensor-quality rules are heuristic candidates. There are no verified tag meanings or per-tag units, so no physical fault interpretation is made.

Source chain:

- Dataset: `scidata_boiler`, provenance `REAL_MEASURED`.
- Selected raw CSV: `xinan_uncompleted_data.csv`; 86,400 rows, 30 numeric signals; source timestamps span 2022-03-27 14:28:54 through 2022-04-01 14:28:49, with 5-second cadence.
- Timestamp timezone is unknown; source timestamps remain naive. They are not current plant telemetry.
- The original ZIP SHA-256 is `1d71829dab7f57b19a7609909a6fee2c5ef4a58863372b609065d99ada398a20`. The dataset audit records extracted CSV SHA-256 `195b5e6e9b1b7c01613eb00f1f684e61aa237938239454dd7a00d86dd9cfdab0` and archive-member/extracted-copy equality. The backend’s `source_sha256` event field currently carries the ZIP hash while `source_file` names the extracted CSV; the UI wording now explicitly describes the audited ZIP/extraction chain.
- Uncompleted anomaly artifact SHA-256: `13483e68341f18cbadf6db7d40569a814de0a0d224795af5063843bfc7a88cea`.
- Uncompleted sensor-fault artifact SHA-256: `bfb0492455444ca6ff86b2ac5ab0baa520e49420c6019f03ca834abd46a806bc`.
- Completed remains separate: its own summaries report 2,048 anomaly events and 10,044 sensor-fault candidate events; it is never mixed into the selected uncompleted variant.

The historical chart is computed in the browser from the returned anomaly and sensor-fault event rows, grouped by the date portion of `detection_timestamp`. Each API request has a 1,000-row tail limit, so this trend is **daily counts among returned tail rows**, not the full 86,400-row series or a full-history count. The timezone is unspecified and the chart is not live.

SteamGuard totals, events and trends now require the selected variant, expected processed output path, `CANDIDATES_ONLY`/`REAL_MEASURED` envelope, matching summary count, expected extracted source filename, audited ZIP hash, source dataset, event variant, provenance and a timestamp. An invalid or mismatched report suppresses the affected values and displays an explanation.

## Real-data-only and visual checks

- No synthetic scenario, synthetic optimization, simulated Twin, benchmark metrics, or Copilot what-if value was reintroduced.
- OpenML steam-output and UCI electricity forecasts remain separate source-specific targets. Plant-demand forecasting remains gated.
- No CSS, layout, component dimensions, colors, typography, spacing or navigation styling changed.
- Screenshots supplied by the user were used as references. A new browser screenshot comparison could not be made.

## Validation results

- `frontend`: `npm test` — **15 passed, 0 failed**.
- `frontend`: `npm run build` — **passed** (`tsc -b` and Vite production build).
- Backend route-table inspection using the project `.venv` — all listed ThermoSync, measured Digital Twin and forecasting path patterns **registered** in the source application.
- Backend suite excluding the previously stalled TestClient modules — **121 passed**, 1,800 NumPy/joblib deprecation warnings.
- Browser E2E against Docker URL — **not completed**. `THERMOGUARD_FRONTEND_URL=http://127.0.0.1:5173 npm run test:browser` stopped at initial navigation with `net::ERR_NETWORK_ACCESS_DENIED`.
- HTTP probes for port 5173 — socket access forbidden by the managed environment.
- `docker compose ps` — Docker Desktop Engine pipe denied: `permission denied ... npipe:////./pipe/dockerDesktopLinuxEngine`.
- Frontend or API Docker container was **not rebuilt/recreated**, since Docker Engine access was denied. No database volume or unrelated service was touched.
- Existing protected Phase 10 state remains 122/124 matched with the same two known forecasting mismatches; this focused work did not modify those artifacts. Raw datasets and SteamGuard processed artifacts were not modified.

## Files changed

- `frontend/src/App.tsx` — Overview readiness now uses measured readiness contracts; 404 errors include the requested route; SteamGuard report/count/trend provenance gates and interpretation notes were tightened.
- `frontend/src/realDataPolicy.js` and `.d.ts` — measured-readiness, request-error, and SteamGuard report validation rules.
- `frontend/tests/real-data-policy.test.mjs` — tests for stale readiness labels, 404 path reporting, and SteamGuard provenance/count suppression.
- This report.

No backend, Docker, CSS, raw-data or processed-artifact file was changed.

## Remaining limitations

The actual Docker-served app at `http://127.0.0.1:5173` and its network responses remain unverified. The exact runtime endpoint responsible for the forecast 404, and whether the service is stale or pointed at another API instance, cannot be established from screenshots alone. A reachable Docker/browser environment is still required to verify that rebuilding the frontend shows the corrected readiness labels and path-specific unavailable messages, and to confirm the API server serving the app contains the registered routes.
