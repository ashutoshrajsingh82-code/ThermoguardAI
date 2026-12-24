# ThermoGuard AI

Industrial steam intelligence, waste heat recovery, thermal energy optimisation, and report-grounded dashboard foundation. The application separates audited measured datasets from explicitly synthetic scenarios and has no industrial control connection.

## Architecture

- `frontend/`: React + TypeScript + Vite, Tailwind CSS, Recharts dashboard.
- `backend/app/api`: versioned HTTP contracts for health, modules, report-backed system overview, SteamGuard, ThermoSync, forecasting, optimisation, data quality, and Copilot.
- `backend/app/modules`: independent bounded contexts for SteamGuard, ThermoSync, forecasting, optimisation, digital twin, and deterministic report-retrieval Copilot.
- `backend/app/models`: SQLAlchemy persistence models for equipment, telemetry, predictions, alerts, and recommendations.
- `backend/alembic`: database schema migrations.
- PostgreSQL stores operational and analytical records. Compose waits for DB readiness and applies migrations before starting the API.

### API contracts

- `GET /api/v1/health` → `{status, database, version}` (503 when DB is unavailable).
- `GET /api/v1/modules` → `{modules: [{id, status, contract}]}`.
- `GET /api/v1/dashboard` → Phase 9 synthetic scenario overview (legacy dashboard alias); response carries `SYNTHETIC_SCENARIO_ONLY` and `real_time_monitoring: false`.
- Phase 9 report-backed read-only endpoints and AI Copilot are documented in `datasets/docs/phase9_integration.md` and the interactive OpenAPI page at `http://localhost:8000/docs`.
- Interactive OpenAPI documentation: `http://localhost:8000/docs`.

Database models form the initial persistence contract. Telemetry is equipment-linked and timestamped; predictions identify module, metric, and horizon; alerts carry severity and acknowledgement state; recommendations identify their originating module and status.

## Run locally

Requirements: Docker Desktop with Compose. For local setup the project uses Python 3.13.x, Node.js 22.x, and npm 10.x.

1. Copy `.env.example` to `.env` and set a unique URL-safe `POSTGRES_PASSWORD`. Compose rejects an empty password.
2. Run `docker compose up --build -d`.
3. Apply the existing database migration: `docker compose --profile tools run --rm migrate`.
4. Open the dashboard at `http://localhost:5173`; API docs at `http://localhost:8000/docs`.
5. Check `/api/v1/health/live` for API process liveness and `/api/v1/health` for database connectivity.

Stop with `docker compose down`. Add `-v` only when you intentionally want to delete the local database volume. Full setup and troubleshooting are in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md).

## Configuration

Compose reads `POSTGRES_PASSWORD` from the root `.env` file and has no committed password fallback. API settings include optional `DATABASE_URL`, bounded database timeouts, `CORS_ORIGINS`, and `LOG_LEVEL`. Without `DATABASE_URL`, the API starts in database-degraded mode and keeps file-backed endpoints available. Structured JSON logs are written to stdout; unexpected request errors return a stable JSON error envelope.

## Extend

Keep module-specific schemas and services inside their module package, expose versioned routes through `backend/app/api`, and add schema changes as Alembic revisions. Synthetic fixtures can be replaced with plant integrations behind those contracts in a later phase.

## Phase 4: dataset preprocessing

Existing Phase 4 outputs and reports are in `data/processed/`. Phase 4 now resolves its audited workbook/archive inputs through `datasets/scripts/input_paths.py`, rooted at the project directory. The path-resolution tests can be run without regenerating outputs: `.venv\Scripts\python.exe -m unittest tests.test_pipeline_input_paths -v`. See `datasets/docs/PHASE11_PATH_COMPATIBILITY_REPORT.md` and `datasets/docs/preprocessing_phase4.md`.

## Phase 5: SteamGuard AI

The explainable, past-only SteamGuard detectors and conservative mass-balance interface are in `backend/app/modules/steamguard/`. Run `.venv\Scripts\python.exe -m backend.app.modules.steamguard.pipeline` to generate per-variant reports under `data/processed/steamguard/`. The completed and uncompleted boiler data stay separate. Statistical events are candidates, not verified plant faults; unknown units and tag mappings remain unresolved, and steam-loss analysis returns `INSUFFICIENT_DATA` until the required verified boundary measurements exist. See `datasets/docs/steamguard_phase5.md`.

## Phase 6: ThermoSync

The unit-checked, provenance-aware waste-heat matching engine is in `backend/app/modules/thermosync/`. Run `.venv\Scripts\python.exe -m backend.app.modules.thermosync.pipeline` to generate inventories, compatibility and recovery reports, assumptions, and seven illustrative digital-twin scenarios under `data/processed/thermosync/`. No verified real source/load mapping or units are available, so measured-data recovery remains `INSUFFICIENT_VERIFIED_MEASUREMENTS`. Synthetic twin values are explicitly labeled and are not industrial estimates. See `datasets/docs/thermosync_phase6.md`.

## Phase 7: Thermal Demand Forecasting

Run `.venv\Scripts\python.exe -m backend.app.modules.forecasting.pipeline` to generate suitability, provenance, and horizon status artifacts under `data/processed/forecasting/`. The current datasets have no verified demand target with units and suitable sampling metadata, so the pipeline reports `INSUFFICIENT_VERIFIED_TARGET` and does not produce forecasts or metrics. Reusable causal baselines and chronological evaluation helpers are implemented but are not run on unverified signals. See `datasets/docs/forecasting_phase7.md`.

## Phase 8: Joint Thermal Energy Optimisation

Run `.venv\Scripts\python.exe -m backend.app.modules.optimisation.pipeline` to produce constraint-checked source/load allocation scenarios under `data/processed/optimisation/`. A standard-library min-cost-flow solver handles the current linear allocation model. Results use explicitly synthetic digital-twin inputs only; verified industrial inputs and demand forecasts remain unavailable, so no real-world savings are claimed. See `datasets/docs/optimisation_phase8.md`.

## Phase 9: Backend integration, dashboard and Copilot

The FastAPI report API and responsive industrial energy dashboard integrate SteamGuard, ThermoSync, Phase 7 forecasting status, Phase 8 optimisation scenarios, data quality, and the digital twin. The report APIs are read-only. Copilot answers from local artifacts/documentation and offers a labeled synthetic what-if calculation through the existing optimizer; it cannot control equipment. No real-time monitoring connection is configured. See `datasets/docs/phase9_integration.md`.

Run the complete stack with Docker Desktop:

```powershell
docker compose up --build
```

Open the dashboard at `http://localhost:5173`, API documentation at `http://localhost:8000/docs`, and health at `http://localhost:8000/api/v1/health`. For local checks, install `backend/requirements.txt` in `.venv`, run the API with `.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload`, then run `cd frontend; npm ci; npm run dev` in another terminal.

## Phase 10: Final validation and demonstration

The Phase 10 artifacts already present under `data/processed/phase10/` are preserved. Phase 10 benchmark inputs now use the same project-root-relative resolver as Phase 4. The compatibility change has not rerun Phase 10 or overwritten its artifacts. See [PHASE11_PATH_COMPATIBILITY_REPORT.md](datasets/docs/PHASE11_PATH_COMPATIBILITY_REPORT.md), [FINAL_VALIDATION_REPORT.md](FINAL_VALIDATION_REPORT.md), and [DEMONSTRATION_GUIDE.md](DEMONSTRATION_GUIDE.md).

## Stabilization and operations

See [PROJECT_STABILITY_AUDIT.md](PROJECT_STABILITY_AUDIT.md) for verified findings and blockers, [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md) for interpreter/dependency setup, [DATABASE_SETUP.md](DATABASE_SETUP.md) for PostgreSQL configuration, [APPLICATION_STARTUP_GUIDE.md](APPLICATION_STARTUP_GUIDE.md) for exact run commands, [SYSTEM_INTEGRATION_TEST_REPORT.md](SYSTEM_INTEGRATION_TEST_REPORT.md) for current integration evidence, [ISSUES_FIXED.md](ISSUES_FIXED.md) for corrections, and [REMAINING_ISSUES.md](REMAINING_ISSUES.md) for unresolved requirements. The app is not considered fully validated until PostgreSQL and the target runtime are available and browser-level checks are completed.

## Phase 17: Deployment readiness

Use [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) for local and Compose startup, environment variables, migrations, datasets, models, health checks, and recovery. Phase 17 configuration hardening is documented in [PHASE17_DEPLOYMENT_READINESS_REPORT.md](datasets/docs/PHASE17_DEPLOYMENT_READINESS_REPORT.md); Docker runtime and browser validation remain outstanding in the managed sandbox.

## Phase 16: Performance and efficiency

The Phase 16 performance report records measured warm series/model cache improvements, reduced initial dashboard requests, the model-cache memory trade-off, and benchmark limits. See [PHASE16_PERFORMANCE_OPTIMISATION_REPORT.md](datasets/docs/PHASE16_PERFORMANCE_OPTIMISATION_REPORT.md) and its [initial baseline](datasets/docs/PHASE16_PERFORMANCE_BASELINE_REPORT.md). Run browser checks with `cd frontend; npm run test:browser` while the local API and Vite development server are available.

## Phase 16.1: Performance visibility

The dashboard Performance page separates historical Phase 16 measurements from live process-local cache counters. Live API latency and process memory are explicitly unavailable because those metrics are not collected. Endpoint contracts, browser evidence, current build sizes, and limitations are recorded in [PHASE16_1_DASHBOARD_PERFORMANCE_VISIBILITY_REPORT.md](datasets/docs/PHASE16_1_DASHBOARD_PERFORMANCE_VISIBILITY_REPORT.md).

## Phase 13: Real dataset integration

Read-only endpoints at `/api/v1/data-integration/datasets` and `/api/v1/data-integration/capabilities` expose actual dataset inventory, provenance and evidence-bounded feature status. `/api/v1/data-integration/datasets/{dataset_id}/series/{field_name}` serves paginated chronological series only for documented OpenML boiler input/output fields and UCI electrical consumption. Values preserve source units and source timestamps; no conversion or synthetic fallback is applied. OpenML steam output is not treated as plant demand. See [PHASE13_REAL_DATA_INTEGRATION_REPORT.md](datasets/docs/PHASE13_REAL_DATA_INTEGRATION_REPORT.md).

## Phase 14: Readiness-gated models

Trained Random Forest models forecast one next sample of OpenML boiler steam-output flow and UCI electricity consumption. The LBNL simulated hot-water benchmark has a separately labeled scenario fault classifier; its Isolation Forest experiment is retained as a poor-discrimination benchmark result. Scientific Data ML anomaly detection and steam-trap classification remain gated by unresolved mappings or absent labels. Model metadata/artifacts and evaluations live under `data/processed/phase14/`; APIs are documented in [API_DOCUMENTATION.md](API_DOCUMENTATION.md) and results in [PHASE14_MODEL_DEVELOPMENT_REPORT.md](datasets/docs/PHASE14_MODEL_DEVELOPMENT_REPORT.md). Thermal/steam demand remains unforecastable.

## Phase 2: Industrial Digital Twin

The digital twin is a deterministic, noiseless lumped-parameter model. Use SI inputs internally: mass flow kg/s, temperature °C for differences (K increments), pressure kPa, heat rate kW, and heat capacity J/(kg·K). The exhaust recovery calculation is `Q_rec = η × ṁ × Cp × (Tin − Tout) / 1000` in kW. Steam demand uses a documented 2.1 MJ/kg equivalent enthalpy proxy; replace this assumption with validated steam tables when connecting to a real plant.

The virtual facility contains a steam boiler, header, high-temperature Process A, water-preheating Process B, independent furnace exhaust, exhaust heat exchanger, and condensate return. Equipment streams and component telemetry are returned with every state snapshot.

Twin contracts:

- `GET /api/v1/digital-twin` — state, equipment, connections, streams, balance, and telemetry.
- `PUT /api/v1/digital-twin/conditions` — update operating conditions.
- `POST /api/v1/digital-twin/step` — generate the next deterministic time sample.
- `GET /api/v1/digital-twin/telemetry?limit=120` — recent time-series snapshots (max 1440).

Scenario values: `normal`, `high_demand`, `boiler_trip`, `furnace_off`, and `steam_leak`. Configure boiler kg/s, Process A/B kW demands, furnace activity (0–1), exchanger efficiency (0–1), steam loss fraction, and ambient conditions. The UI polls current state and offers sliders plus scenario selection.

Boiler balance closes as input = delivered heat + steam losses + residual. Furnace exhaust sensible input partitions into exchanger duty and rejected exhaust heat. Heat exchanger duty follows the recovered-heat equation and is capped at the remaining Process B demand. No random noise is applied, so residuals are zero to floating-point precision.
