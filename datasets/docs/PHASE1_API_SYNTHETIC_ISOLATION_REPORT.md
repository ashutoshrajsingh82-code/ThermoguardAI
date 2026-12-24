# Phase 1 — API-Level Synthetic Data Isolation

## Status

Operational API isolation is implemented for the audited synthetic/simulated scenario routes. The API now returns `INSUFFICIENT_REAL_DATA` when verified inputs are absent, and preserves source-specific OpenML/UCI forecasting. Full backend HTTP-suite validation remains blocked by the managed Windows TestClient stall; direct route contracts and the non-TestClient backend suite passed.

No raw dataset, model artifact, processed report, simulator implementation, or historical report was deleted or regenerated intentionally. No database volume was touched. No frontend stylesheet, theme, layout, or visual component was changed.

## API changes

### System overview

`GET /api/v1/system/overview` and the dashboard alias no longer return `synthetic_scenario_kpis` or use scenario comparison values to derive plant KPIs. Plant supply, recovery, demand and energy-reduction fields remain null. The response uses `INSUFFICIENT_REAL_DATA`, `provenance: NONE`, `data_available: false`, a concise message and missing requirements. Audited historical OpenML/UCI source observations remain available with their source identity and `REAL_MEASURED` provenance; they are explicitly static records, not live site telemetry. `/health` and `/health/live` behavior was not changed.

### ThermoSync

The operational source/load routes return empty measured inventories. Compatibility and recovery routes return empty results, missing evidence requirements and `calculation_performed: false`; no scenario-derived values are copied into the response. The measured readiness route remains fail-closed and now reports the common insufficient-data status.

### Optimisation

Scenario and scenario-allocation routes no longer return Phase 8 synthetic scenario outputs. Measured optimisation continues to call the validated measured optimizer and maps its unavailable-input states to `INSUFFICIENT_REAL_DATA`. The legacy what-if request remains schema-validated for compatibility, but its handler no longer calls the synthetic optimizer and returns a no-calculation response.

### Digital Twin

`/digital-twin/state` and the digital-twin router's state, conditions, step and telemetry routes no longer invoke or expose the simulator. They report no verified historian connection and list missing telemetry requirements. The simulator module and its historical artifacts remain intact. The separate measured-state endpoint remains available for historical, registry-backed measured source records and states that the data is not live plant telemetry.

### SteamGuard

Measured-source statistical and sensor-quality event routes remain available as heuristic candidates with source identity, timestamp, provenance and unresolved meaning/unit caveats. They are not confirmed faults. The LBNL benchmark report endpoint now returns an empty `INSUFFICIENT_REAL_DATA` result, and simulated LBNL classifier inference is blocked at `/api/v1/models/anomaly/lbnl-boiler`.

### Model status and inference

The operational registry and `/models/status` now include the OpenML boiler-output and UCI electricity models, plus the blocked plant-demand gate. Their actual targets, provenance, units/cadence and limitations remain distinct. LBNL Random Forest, Isolation Forest and XGBoost benchmark results are excluded from operational model metrics and inference. The existing `/models/forecast/{model_id}/next` and evaluation routes for OpenML and UCI were preserved.

The registry no longer reports the LBNL XGBoost artifact as an active or candidate operational model. The artifact/report discrepancy discovered in the preceding audit is resolved at the API surface by excluding it from operational status; its historical files remain unchanged.

### Copilot

Copilot no longer reads synthetic ThermoSync compatibility or optimisation reports and no longer executes synthetic what-if optimisation. Such questions return missing measured fields and an ingestion action. Catalogue, mapped measured-series and source-specific measured-model evaluation retrieval remain available. SteamGuard answers retain candidate-only wording.

## Files modified

- `backend/app/api/phase9.py`
- `backend/app/api/model_development.py`
- `backend/app/main.py`
- `backend/app/modules/digital_twin/router.py`
- `backend/app/modules/copilot/service.py`
- `backend/app/modules/ml_architecture/registry.py`
- `API_DOCUMENTATION.md`
- `tests/test_api_phase9.py`
- `tests/test_data_integration.py`
- `tests/test_forecast_routes_direct.py`
- `tests/test_measured_digital_twin.py`
- `tests/test_measured_optimisation_api.py`
- `tests/test_measured_optimisation_readiness.py`
- `tests/test_measured_thermosync_readiness.py`
- `tests/test_ml_architecture.py`
- `tests/test_model_development_api.py`
- `tests/test_real_data_api_isolation.py`
- `tests/test_steamguard_identity_api.py`
- `tests/test_system_overview_real_data.py`

## Frontend contract check

No frontend source or CSS was changed. Existing components use permissive response records and remain able to parse the updated API envelopes; empty scenario arrays do not create synthetic chart points. However, some scenario labels, selectors and what-if controls still describe capabilities that the API now blocks. The current what-if UI can receive an insufficient-data envelope but does not yet render its message/missing-requirements fields as a dedicated state. Phase 2 should update those existing components to consume the new envelope and remove/hide synthetic-only operational controls, preserving the current visual design. This is a known user-facing follow-up, not a backend fallback.

## Validation

Commands used:

```powershell
.\.venv\Scripts\python.exe -m py_compile backend/app/api/phase9.py backend/app/api/model_development.py backend/app/main.py backend/app/modules/digital_twin/router.py backend/app/modules/copilot/service.py backend/app/modules/ml_architecture/registry.py
.\.venv\Scripts\python.exe -m pytest tests/test_real_data_api_isolation.py -vv -x
.\.venv\Scripts\python.exe -m pytest tests/test_real_data_api_isolation.py tests/test_system_overview_real_data.py tests/test_measured_digital_twin.py tests/test_measured_optimisation_api.py tests/test_measured_optimisation_readiness.py tests/test_measured_thermosync_readiness.py tests/test_steamguard_identity_api.py tests/test_forecast_routes_direct.py tests/test_ml_architecture.py -q
.\.venv\Scripts\python.exe -m pytest tests --ignore=tests/test_api_phase9.py --ignore=tests/test_data_integration_api.py --ignore=tests/test_model_development_api.py --ignore=tests/test_performance_api.py -q
npm test
npm run build
```

The attempted HTTP suite command was:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_api_phase9.py tests/test_model_development_api.py -q
```

It stalled before the first test result in this managed Windows environment and was interrupted. It is not counted as successful.

Results:

- Python compile checks: passed.
- Direct real-data isolation route tests: 5 passed.
- Focused direct route and model-preservation tests: 32 passed.
- Backend suite excluding four TestClient files: 121 passed, 1,800 NumPy/joblib deprecation warnings.
- Frontend tests: 8 passed.
- Frontend production build: passed.
- `git diff --check` on changed files: passed; Git emitted only existing LF-to-CRLF conversion warnings.
- A fresh run of `tests/test_api_phase9.py` and `tests/test_model_development_api.py` stalled before emitting a first test result in the managed Windows environment. It was interrupted; it is not reported as a pass. `tests/test_data_integration_api.py` and `tests/test_performance_api.py` were also excluded from the full run because they use the same TestClient strategy. Direct route-function tests cover the changed response contracts without local TCP.
- The Phase 10 protected artifact manifest remains **122/124 matched**. The only mismatches are the previously known `data/processed/forecasting/data_suitability_assessment.json` and `data/processed/forecasting/model_metadata.json`. All **80/80 raw dataset entries** matched their recorded SHA-256 values. No tests in this run wrote differences to other manifest-protected files.
- OpenML and UCI source-specific inference passed in `tests/test_forecast_routes_direct.py`; the plant-demand gate remains blocked.

## Remaining limitations

1. The managed Windows TestClient stall prevented fresh full HTTP integration validation. Direct route checks and frontend/API contract tests do not replace browser/server HTTP verification.
2. The frontend still contains scenario-mode labels and controls. The backend returns no synthetic measurements or allocations, but a Phase 2 UI pass should show the new insufficient-data response directly rather than blank scenario panels.
3. Historical measured public data is not a live connection to a ThermoGuard customer plant. No verified plant demand, measured source/load pair, real fault labels or live historian data are available.
4. The LBNL model artifacts and research reports remain on disk, as required; they are excluded from operational API outputs, not erased.
5. The two existing forecasting artifact hash mismatches remain unchanged and are not concealed by this phase.

**Phase 1 API isolation status:** implemented; full API integration validation is partially blocked. This does not certify a strict real-data-only frontend or end-to-end application. Phase 2 remains necessary for dashboard consumer cleanup.
