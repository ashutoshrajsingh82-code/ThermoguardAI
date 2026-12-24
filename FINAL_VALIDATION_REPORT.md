# ThermoGuard AI Phase 10 — Final validation report

**Status: VALIDATION PASS WITH DATA GATES.** This is an engineering validation of the implemented software and synthetic demonstration path, not a production-readiness or industrial-performance certification.

## Scope and method

Inspected the existing architecture, Phases 1–9 documentation, dataset audits/mappings, Phase 4–8 reports, Phase 9 API/UI, and automated tests. The repeatable runner is `datasets/scripts/phase10_validate.py`; it reads the original datasets and existing reports, executes preprocessing in memory without writing output, calls report API routes in-process, and writes only `data/processed/phase10/`.

The runner hashes raw inputs and Phase 4–8 processed artifacts before and after validation. **50 files were fingerprinted; no upstream file hash changed.** The SHA-256 values are recorded in `data/processed/phase10/validation_summary.json`. Raw files were not changed; no prior-phase pipeline/report generation was invoked.

## Workflow validation

| Workflow stage | Result | Evidence / boundary |
|---|---|---|
| Ingestion and provenance | PASS | Phase 3 audit/manifest records exist; Phase 4 reports retain source hashes and rows. |
| Preprocessing | PASS | Both measured boiler variants remain separate; Phase 4 row-preservation checks pass. Read-only timing below. |
| SteamGuard | PASS, advisory only | Existing measured-data candidate artifacts and deterministic synthetic normal/abnormal/missing-sensor paths; no verified fault labels, tag meanings, or physical units. Metrics such as precision/recall/F1 are not available. |
| ThermoSync | GATED for measured data | `INSUFFICIENT_VERIFIED_MEASUREMENTS`; synthetic compatibility and thermal calculations remain explicitly labeled. |
| Forecasting | GATED | `INSUFFICIENT_VERIFIED_TARGET`; no predictions or forecasting accuracy metrics. |
| Optimisation | PASS for synthetic scenarios | 8 scenarios in existing report; 7 optimal cases pass constraint validation, one correctly returns `INSUFFICIENT_INPUTS`. Maximum synthetic load-balance residual: **0.0 kWh**. |
| Backend API | PASS | Six representative report endpoints returned HTTP 200 in benchmark; schema/validation/error cases covered by tests. A local Uvicorn process returned HTTP 200 from overview and `real_time_monitoring=false`. |
| Dashboard | PASS build | Production build succeeds. Browser-based loading and interaction timing were not measured in this environment. |
| Copilot | PASS within scope | Grounding and numeric in-memory what-if are covered by API tests; local report/document retrieval only, not a generative model. |

The Phase 10 synthetic scenarios are deterministic and labeled `DIGITAL_TWIN_SYNTHETIC`: normal operation; a generic abnormal signal; missing/nonfinite sensor input; recovery enabled; unavailable source; reduced exchanger effectiveness; increased demand; insufficient-input optimization; and a combined SteamGuard/ThermoSync/forecast/optimization trace. These fixtures are software demonstrations and carry no plant identity, physical sensor units, or real-world fault evidence.

## Performance measurements

Environment-specific measurements from the current `.venv`/Windows workspace; API numbers are in-process `TestClient` medians over two sequential requests, not network or production load tests.

| Operation | Rows/requests | Median / elapsed |
|---|---:|---:|
| Zenodo `steam_G` read + preprocessing in memory | 4,332 × 24 | 542 ms |
| Zenodo `steam_P` read + preprocessing in memory | 4,332 × 24 | 370 ms |
| Boiler completed read + preprocessing in memory | 86,400 × 31 | 3,719 ms |
| Boiler uncompleted read + preprocessing in memory | 86,400 × 31 | 3,625 ms |
| API system overview | 2 requests | 3.76 ms |
| API SteamGuard anomaly tail | 2 requests | 14.65 ms |
| API ThermoSync compatibility | 2 requests | 1.73 ms |
| API forecasting gate | 2 requests | 1.92 ms |
| API optimization scenarios | 2 requests | 1.42 ms |
| API data quality | 2 requests | 3.48 ms |
| Deterministic demo construction, including synthetic optimizer cases | one run | 27.75 ms |

Preprocessing timing includes reading the raw workbook/archive and applying the Phase 4 pure transform with output collection disabled; **no processed file was written**. Frontend lazy loading reduced the measured initial JS bundle from about 713 KB to **264 KB**, with a deferred chart bundle of **449 KB** (uncompressed). Memory use and browser load time were not measured.

## Reliability and startup

- Automated checks cover malformed row shapes, no input mutation, empty/corrupt JSONL event reports, missing report responses, invalid query/body values, unsupported optimizer scenario, unavailable forecast target, Copilot evidence grounding, and infeasible/insufficient optimization inputs.
- Missing optional Isolation Forest dependencies are handled as a skipped detector in the existing Phase 5 report; no unavailable dependency is silently substituted.
- The local application was started with the project `.venv` interpreter and returned an HTTP 200 overview response. The Docker Compose configuration validates, but Docker container startup/build could not be exercised: the Docker Desktop Linux engine named pipe was unavailable (`failed to connect to the docker API ... dockerDesktopLinuxEngine ... The system cannot find the file specified`).
- Empty reports are handled as empty data by event-report reading; corrupt JSON produces a controlled invalid-report API error.

## Test and build results

- Backend: **52 tests passed** (`.venv\Scripts\python.exe -m unittest discover -s tests -v`).
- Frontend: **3 tests passed** (`npm test`).
- Frontend TypeScript/production build: **passed**, no chunk-size warning after lazy loading.
- `docker compose config`: **passed**.
- Local Uvicorn startup + HTTP overview request: **passed**.
- Phase 10 preservation check: **passed**, 50 hashes unchanged.

## Remaining limitations

No verified live facility connection exists. Boiler tag meanings/units and Zenodo numbered columns remain unresolved. Consequently measured steam-loss analysis, measured source/load matching, and a valid demand forecast remain blocked. Phase 8 savings-like comparisons are sensitivity results from synthetic twin inputs only. SteamGuard flags are screening candidates without labeled fault ground truth. Docker runtime, browser performance, memory, cybersecurity, operational safety, high availability, and production load have not been validated. See [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) for details.

## Reproduction

From the project root, run:

```powershell
.\.venv\Scripts\python.exe datasets\scripts\phase10_validate.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd frontend
npm test
npm run build
cd ..
docker compose config
```

For a live local dashboard/API demo, see [DEMONSTRATION_GUIDE.md](DEMONSTRATION_GUIDE.md). OpenAPI and endpoint details are in [API_DOCUMENTATION.md](API_DOCUMENTATION.md).
