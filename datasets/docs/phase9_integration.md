# Phase 9 — Backend integration, industrial dashboard, and Copilot

## Run the application

Preferred complete stack (API, PostgreSQL, and dashboard):

```powershell
docker compose up --build
```

Open the dashboard at `http://localhost:5173`, interactive API schemas at `http://localhost:8000/docs`, and health at `http://localhost:8000/api/v1/health`.

For local development, install the backend requirements into `.venv`. Start the API from the project root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

The browser client uses `http://localhost:8000/api/v1` by default; override with `VITE_API_BASE_URL` if needed. Local API report endpoints do not require a database connection, but `/health` reports the database state. Docker starts PostgreSQL and applies the existing migration before the API.

## API endpoints

All Phase 9 report endpoints are GET/read-only, with the exception of the Copilot POST which only retrieves information and runs an in-memory what-if calculation. None writes to or controls industrial equipment. FastAPI request/response schemas and endpoint summaries are available in generated OpenAPI.

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/system/overview` and legacy `GET /api/v1/dashboard` | Synthetic scenario KPIs, forecast/data gates, explicit no-live-connection status |
| `GET /api/v1/digital-twin/state` | Labeled synthetic twin state |
| `GET /api/v1/steamguard/anomalies?variant=completed\|uncompleted&limit=100` | Paginated-tail anomaly candidates and summary |
| `GET /api/v1/steamguard/sensor-faults?...` | Sensor fault candidates and event counts |
| `GET /api/v1/thermosync/heat-sources`, `/heat-loads`, `/compatibility`, `/recovery-potential` | Source/load inventories and recovery compatibility |
| `GET /api/v1/forecasting?horizon_minutes=15\|30\|60` | Forecast status and prediction records when available; currently `INSUFFICIENT_VERIFIED_TARGET` |
| `GET /api/v1/optimisation/scenarios` | Baseline and sensitivity comparison |
| `GET /api/v1/optimisation/allocations/{scenario_name}` | Allocation and constraint report for one scenario |
| `GET /api/v1/optimisation/measured-readiness` and `POST /api/v1/optimisation/measured` | Separate measured-input readiness and solve; POST accepts ThermoSync source/load IDs only and blocks without validated records/engineering constraints |
| `GET /api/v1/data-quality` | Dataset hashes, missing-cell counts, mapping status, provenance and freshness limitations |
| `POST /api/v1/copilot/ask` | Report-grounded answer and optional numeric twin what-if |

Errors use meaningful HTTP status codes and response details: malformed parameters return 422, unknown scenarios 404, missing report artifacts 503, and invalid report JSON 500. Event endpoints constrain variants and result limits. Copilot question length and what-if parameter ranges are validated with Pydantic.

## Dashboard sections

- **Overview:** scenario external supply, recoverable heat, twin thermal load, and modeled 24-hour external-energy reduction; chart compares actual optimization scenario outputs.
- **SteamGuard:** separate completed/uncompleted anomaly and sensor-fault candidates, recent event rows, severity, evidence, and recent report-event counts by date.
- **ThermoSync:** synthetic source/load inventories, temperature compatibility, approach/schedule status, and the combined source-depletion allocation visualization.
- **Forecasting:** horizon selector and explicit unavailable gate; no placeholders are rendered as forecasts.
- **Optimisation:** synthetic scenario comparison and what-if remain separate from a measured-input solve. The measured solve is blocked unless the validated ThermoSync inventory and engineering constraints are available; returned allocations are calculated estimates, not observed savings.
- **Data quality:** real/synthetic provenance, source hashes, missing-cell counts, unverified mapping status, and static artifact freshness.
- **Digital twin:** read-only synthetic equipment state and balance; no controls are presented in this dashboard.
- **Copilot:** local report/document retrieval and explicitly synthetic parameterized optimization what-if.

## Copilot grounding and safety

This Copilot is deterministic retrieval and templating over checked-in reports/documentation, not a generative model. It returns relevant report paths and limitations. Numerical questions require the explicit what-if form and invoke `LinearThermalOptimizer` using Phase 6 twin-derived inputs; values are labeled `DIGITAL_TWIN_SYNTHETIC`. Missing or invalid report inputs return errors, and a missing verified demand forecast is never replaced. Copilot has no equipment-control functions. Existing digital-twin simulation mutation endpoints only affect the software twin, never industrial equipment.

## Data and system limitations

The measured boiler tags still lack verified tag mappings and units; Zenodo's numbered columns are unmapped and have no row timestamps. Phase 7 has no verified thermal/steam demand target. Phase 6 has no verified measured source/load pair. Thus the overview and optimization comparisons use synthetic twin scenarios; scenario external-energy reduction is not actual energy or cost savings. SteamGuard events remain heuristic candidates. The app reads static artifacts and a local deterministic twin snapshot; it does not provide real-time industrial monitoring.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd frontend
npm test
npm run build
```

Backend tests cover API response schemas, validation and missing-report errors, Copilot factual grounding, and numerical what-if execution, alongside the existing Phase 4–8 tests. Frontend client tests verify URL construction and error handling; `npm run build` type-checks and bundles the dashboard.
