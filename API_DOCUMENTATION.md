# API documentation

Interactive OpenAPI is served at `http://localhost:8000/docs`; machine-readable schema is `http://localhost:8000/openapi.json`. API route models are implemented in `backend/app/api/phase9.py` and `backend/app/main.py`.

## Read endpoints

| Method and path | Response / behavior |
|---|---|
| `GET /api/v1/health` | API/database health; 503 if database unavailable |
| `GET /api/v1/health/live` | API process liveness; does not require PostgreSQL |
| `GET /api/v1/modules` | Module integration state |
| `GET /api/v1/dashboard`, `GET /api/v1/system/overview` | Measured-source overview; plant KPIs are unavailable when verified site measurements are absent; no scenario KPIs are returned |
| `GET /api/v1/digital-twin/state`, `GET /api/v1/digital-twin` | `INSUFFICIENT_REAL_DATA`; no measured plant state or simulator snapshot is returned |
| `PUT /api/v1/digital-twin/conditions`, `POST /api/v1/digital-twin/step`, `GET /api/v1/digital-twin/telemetry` | `INSUFFICIENT_REAL_DATA`; simulator updates, ticks and synthetic telemetry are disabled on the operational API |
| `GET /api/v1/digital-twin/measured-state` | Read-only historical public dataset source records resolved through the versioned equipment/tag registry; explicitly dataset-scoped, not customer-plant telemetry, and no synthetic fallback |
| `GET /api/v1/steamguard/anomalies?variant=completed&limit=100` | Candidate events; variant is `completed` or `uncompleted`; limit is bounded |
| `GET /api/v1/steamguard/sensor-faults?variant=completed&limit=100` | Sensor quality/fault candidates |
| `GET /api/v1/thermosync/heat-sources`, `GET /api/v1/thermosync/heat-loads` | Empty measured inventory plus `INSUFFICIENT_REAL_DATA` until verified records are registered |
| `GET /api/v1/thermosync/compatibility` | Empty measured compatibility plus missing requirements; no scenario pair values |
| `GET /api/v1/thermosync/recovery-potential` | `INSUFFICIENT_REAL_DATA`; calculated power/energy are null and calculation is false |
| `GET /api/v1/forecasting?horizon_minutes=15` | Status/predictions for 15, 30 or 60 minutes; currently insufficient verified target |
| `GET /api/v1/optimisation/scenarios`, `GET /api/v1/optimisation/allocations/{scenario_name}` | `INSUFFICIENT_REAL_DATA`; synthetic scenario allocations are not returned |
| `GET /api/v1/optimisation/measured-readiness` | Real-measured ThermoSync inventory and verified engineering-constraint readiness; never uses synthetic inputs |
| `POST /api/v1/optimisation/measured` | Selects measured source/load IDs from the validated ThermoSync inventory, validates constraints, then solves; blocks if evidence is missing |
| `GET /api/v1/data-quality` | Source hashes, mapping completeness, missing-cell/provenance status |
| `GET /api/v1/performance/benchmarks` | Fixed historical Phase 16 local before/after measurements with capture date, environment and per-row sample counts where recorded. Browser run sample count is explicitly unavailable because it was not recorded. These are audit artifacts, not current runtime telemetry. |
| `GET /api/v1/performance/runtime` | Timestamped API-worker process-local model/series cache counters and runtime environment; API latency and process memory include null values, zero samples and `UNAVAILABLE` status because those metrics are not instrumented. Does not load models or read dataset artifacts. |
| `GET /api/v1/data-integration/datasets` | Locally present audited dataset files, tables, source hashes, schema and verified canonical fields |
| `GET /api/v1/data-integration/capabilities` | Evidence-bounded feature capability matrix, required measurements/units and blockers |
| `GET /api/v1/data-integration/datasets/{dataset_id}/series/{field_name}?offset=0&limit=500` | Chronological page of a whitelisted source-described real field (limit 1–1000), with original row/timestamp, source unit notation, SHA-256 and provenance |
| `GET /api/v1/models/status`, `GET /api/v1/models/registry` | Operational source-specific model metadata for OpenML and UCI; LBNL RF, Isolation Forest and XGBoost benchmarks are excluded |
| `GET /api/v1/models/forecast/{model_id}/next` | One-step inference from the latest 12 stored source observations for an available OpenML boiler-output or UCI electricity model |
| `POST /api/v1/models/anomaly/lbnl-boiler`, `GET /api/v1/steamguard/benchmark/lbnl` | `INSUFFICIENT_REAL_DATA`; simulated LBNL inference and metrics are not exposed as operational results |

### Dataset registration and audit contract

New files are first registered in staging with `python -m datasets.scripts.stage_audit`. The non-destructive command emits a source inventory, SHA-256 checksum report, schema/sample/statistics report, timestamp and cadence report, missingness report, field mapping report, provenance classification and capability matrix. Staged registrations appear in the dataset catalogue, but cannot satisfy active dashboard capability gates.

The active `GET /api/v1/data-integration/capabilities` response is derived from the active dataset inventory, source audit reports and `datasets/mappings/canonical_real_fields.json`. A field is counted as verified only when its source header exists in the audited schema and the mapping contains documented meaning and unit evidence plus reviewer attribution. Numeric type or a plausible header is insufficient. A feature can become `REAL_DATA_READY` only when its explicit `required_verified_fields` are all satisfied; otherwise its response includes evidence and the blockers behind its status. Existing source mappings with unresolved units remain semantically mapped but are not counted as verified fields.

To promote a staged dataset, review its source/license and provenance, validate each cited semantic and unit mapping against the authoritative documentation, then separately add it to the active registry and canonical mapping and run the normal audit/report process. The staging command does not edit active registry files, raw data or processed artifacts. Full operating instructions and the mapping JSON contract are in [DATASET_REGISTRATION_AND_AUDIT_PIPELINE.md](datasets/docs/DATASET_REGISTRATION_AND_AUDIT_PIPELINE.md).

The canonical series allowlist currently contains six OpenML 41170 boiler input/output fields and UCI `Usage_kWh` electricity consumption. The OpenML endpoint preserves its source unit notation and does not establish steam output as plant demand. Scientific Data and Zenodo fields with incomplete local tag/column mappings return 409; no synthetic fallback is used. Missing datasets return 404, schema/checksum failures return 409, and invalid pagination returns 422.

The measured digital-twin readiness view uses `datasets/registry/equipment_tag_registry.v1.json` (registry version 1) to associate source-documented OpenML boiler tags with dataset-scoped `WaterInput` and `SteamOutput` roles. These are historical public measurements, not customer-site equipment identities or live telemetry. Source timestamps and unit notation are preserved; unspecified timezone and unresolved unit basis are quality flags. The simulator remains in the repository for research/history but its state and controls are blocked from operational API routes.

Model IDs are `openml_steam_output_flow_1step` and `uci_electricity_usage_1step`. They predict their named source series one sample ahead and do not represent plant thermal-demand forecasts. The LBNL anomaly route returns `INSUFFICIENT_REAL_DATA`; its simulated classifier and metrics are excluded from operational status and registry payloads. Unknown forecast models return 404, unavailable model/source artifacts 503, invalid input 422, and source/model checksum mismatches 409. Historical benchmark documentation remains in `datasets/docs/PHASE14_MODEL_DEVELOPMENT_REPORT.md` and is not exposed as real operational performance.

## Copilot

`POST /api/v1/copilot/ask` accepts `{ "question": "..." }` and optional what-if parameters for backward request compatibility; a what-if request returns `INSUFFICIENT_REAL_DATA` and does not run the synthetic optimizer. The response includes `mode`, structured `evidence`, `missing_fields` and `ingestion_action` where needed. Numerical evidence carries source, unit, time range/split and provenance; model metrics identify the source-specific target and evaluation report. Dataset inventory counts identify their audit snapshot and count units. Unavailable plant facts return an explicit missing-field list and ingestion action.

Retrieval uses the current audited local dataset catalogue, explicitly mapped measured series and source-specific model evaluation/metadata reports. Plant facts are not inferred from benchmark or synthetic sources. Legacy `what_if` request parameters are accepted for request compatibility but return `INSUFFICIENT_REAL_DATA`; no synthetic calculation is executed.

Errors: invalid inputs 422; missing artifacts 503; invalid JSON/read failures 500. Report endpoints are read-only. No API route constitutes real-time monitoring.

## Phase 15 dashboard integration addendum

The dashboard uses the bounded series tail endpoint at `GET /api/v1/data-integration/datasets/{dataset_id}/series/{field_name}/tail?limit=120` and stored evaluation tail at `GET /api/v1/models/forecast/{model_id}/evaluation?limit=120`. The two forecast model experiences remain source-specific and retain their original units, cadence, dataset id, provenance, model version, test metrics, baseline metrics and limitations. Phase 7 demand forecasting remains gated. The Phase 2 frontend removes synthetic scenario panels and controls from operational views. Browser-level API response verification remains environment dependent and is not claimed by this document.

`GET /api/v1/digital-twin/measured-state` returns `MEASURED_HISTORICAL_SOURCE_RECORDS` when records are available. Its data identifies `source_scope=HISTORICAL_PUBLIC_DATASET_ROLES_NOT_CUSTOMER_PLANT_ASSETS`, `plant_telemetry=false` and `real_time_monitoring=false`. These source measurements retain `REAL_MEASURED` provenance for their public dataset origin; they must not be interpreted as measurements from the user's plant. The dashboard renders records only when this complete scope contract is present.

Operational ThermoSync and optimisation endpoints return explicit insufficient-data states and no scenario allocations or recovery estimates. Demand forecasting remains `INSUFFICIENT_VERIFIED_TARGET` with empty predictions. OpenML boiler-output and UCI electricity models remain separate historical source-specific models; neither is a plant-demand model. LBNL simulated benchmark models are excluded from the operational registry and inference. SteamGuard results are advisory candidate events, not confirmed faults or calibrated probabilities. Performance benchmark records are historical Phase 16 measurements; runtime cache counters are worker-local and unsupported latency/memory values remain unavailable.

The API client caches GET responses for five seconds and shares in-flight GET requests. Explicit refresh clears the cache and forces fresh GETs. POST requests are never cached. The frontend has six tests covering URL construction, API errors, request deduplication, cache refresh and uncached writes.

## Phase 16.1 performance endpoints

Both endpoints are read-only. Benchmark response values are labelled `HISTORICAL_PHASE16_BENCHMARK` and preserve the environment/method limits from the Phase 16 reports. Runtime values are labelled `LIVE_RUNTIME`; cache counts are scoped to the worker serving that request and reset on worker restart. The service intentionally does not infer latency, memory, model health, or plant conditions from cache counters. See [PHASE16_1_DASHBOARD_PERFORMANCE_VISIBILITY_REPORT.md](datasets/docs/PHASE16_1_DASHBOARD_PERFORMANCE_VISIBILITY_REPORT.md).
