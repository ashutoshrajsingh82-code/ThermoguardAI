# ThermoGuard AI — Phase 2.1 Browser Validation Report

**Validation date:** 2026-12-23 UTC
**Status: FAIL**

Browser and network validation could not be completed in this managed Windows environment. Frontend unit tests, TypeScript/production build, and the available direct backend suite passed. No live-browser or HTTP response claims are made.

## Environment

- Windows workspace: `D:\Thermoguard AI`
- Python: project `.venv`, Python 3.13.4
- Node.js: v22.13.1; npm 10.9.2
- Chrome executable configured by the existing E2E test: `C:\Program Files\Google\Chrome\Application\chrome.exe`
- Docker Desktop engine: unavailable to this session; `docker compose ps` failed with permission denied on `npipe:////./pipe/dockerDesktopLinuxEngine`.
- Loopback: local requests to `127.0.0.1:5174` and `localhost:8000` failed with socket access forbidden.

## Services and browser

The configured Docker services could not be checked or started because the Docker Engine pipe was inaccessible. The API and frontend were not reachable on their configured local ports. No databases, Docker volumes, or service state were reset.

The E2E command was run:

```powershell
cd frontend
npm run test:browser
```

It failed at initial navigation with `page.goto: net::ERR_NETWORK_ACCESS_DENIED at http://127.0.0.1:5174/`. The browser test therefore did not inspect or capture any page. This failure is not counted as a passing browser test. No new screenshots were captured and no visual screenshot comparison was possible.

The stylesheet files were not changed. The dashboard’s intended visual content differs because synthetic panels and controls were removed, but browser rendering and responsive behavior remain unverified in this run.

## Page and integration review

Static component and request-path review was completed against the Phase 1 isolation report and API documentation. Live browser rendering and network responses remain unverified.

| Page | Current frontend behavior from source | Browser verified |
|---|---|---|
| Overview | Plant KPIs are unavailable. Source observations pass a measured-provenance, finite-value, unit and timestamp gate. | No |
| SteamGuard | Measured-source events remain candidates; UI says candidates are not confirmed failures. LBNL benchmark report is no longer requested or rendered. | No |
| ThermoSync | Uses the measured-readiness response, shows missing inputs and unavailable recovery. Synthetic inventory, compatibility and recovery views are removed. | No |
| Optimisation | Uses measured-readiness only; solve remains disabled without complete measured inventories. Synthetic scenarios, allocations and savings panels are removed. | No |
| Forecasting | Plant demand remains gated. OpenML and UCI are separate selector entries and their endpoints are selected by model ID. Evaluation display requires `REAL_MEASURED`, `chronological_test`, dataset, target and unit. Prediction display requires `REAL_MEASURED`, finite prediction, unit and both timestamps. | No |
| Data Quality | Continues to show dataset audit/provenance catalogue metadata. It does not show simulated benchmark metrics or predictions. | No |
| Copilot | Sends only `{ question }`; UI suppresses synthetic what-if and simulated benchmark responses. | No |
| Digital Twin | Uses measured-state endpoint only and states that live plant telemetry is not connected. | No |
| Performance | Existing historical benchmark panel is explicitly historical; live unsupported metrics remain unavailable. | No |

### Static request paths

- Overview: `/system/overview`, `/health`, `/models/status`, `/data-integration/datasets`, `/data-integration/capabilities`.
- SteamGuard: measured anomaly and sensor-fault candidate reports for the chosen variant. No LBNL benchmark request.
- ThermoSync: `/thermosync/measured-readiness` only.
- Forecasting: `/forecasting`, `/models/status`, `/models/registry`, plant-demand status, and the selected OpenML or UCI evaluation and next-prediction endpoints.
- Optimisation: `/optimisation/measured-readiness` only. The measured solve can be called only when readiness reports complete measured sources and loads.
- Digital Twin: `/digital-twin/measured-state` only.
- Copilot: `POST /copilot/ask` with the question only; no `what_if` parameters.

This is a source-code request trace, not captured browser network traffic. It cannot prove the responses returned by a running service.

## Automated validation

- `cd frontend && npm test`: **13 passed, 0 failed**.
- `cd frontend && npm run build`: **passed**. This runs `tsc -b` and `vite build`.
- `git diff --check` for changed frontend files: **passed**.
- `cd frontend && npm run test:browser`: **1 failed before page inspection** because Chrome navigation to the local Vite port returned `net::ERR_NETWORK_ACCESS_DENIED`.
- Backend available suite:

  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests --ignore=tests/test_api_phase9.py --ignore=tests/test_data_integration_api.py --ignore=tests/test_model_development_api.py --ignore=tests/test_performance_api.py -q
  ```

  **121 passed**, 1,800 NumPy/joblib deprecation warnings, in 30.63 seconds. The ignored files use the previously stalled TestClient strategy.
- Fresh TestClient attempt:

  ```powershell
  .\.venv\Scripts\python.exe -m pytest tests/test_api_phase9.py tests/test_model_development_api.py -q
  ```

  The process produced no test output and was stopped after 20 seconds. This is a timeout, not a pass. Phase 1’s report separately records that these suites stalled before the first result; Phase 2.1 does not establish a root cause or claim HTTP coverage.
- Docker command: `docker compose ps` failed before reporting service state because access to the Docker Desktop Linux Engine named pipe was denied.

## Leakage search

The operational bindings for synthetic scenario inventories, scenario comparisons, allocations, Digital Twin simulator values, Copilot `what_if`, and the LBNL inference/report route were removed from `App.tsx`. `realDataPolicy.js` rejects synthetic and simulated benchmark provenance for Copilot answers and applies explicit gates to measured overview values, model registry rows, predictions and evaluations.

Remaining source references are guards or provenance catalogue metadata. In particular, Data Quality may identify a dataset’s `SIMULATED_BENCHMARK` origin as audit metadata; no associated benchmark metric or prediction is shown as an operational result. Historical artifacts remain on disk but are not operational UI bindings.

Because the running API was inaccessible, response-level leakage is **not verified**. No claim is made that an unused API endpoint cannot return a synthetic payload; Phase 1’s documented API isolation and passing direct-route tests provide the available evidence.

## Protected artifacts and data

No raw dataset or protected Phase 10 artifact was modified by this phase. The known Phase 10 protected state remains **122/124 matched**, with the same two previously documented mismatches:

| File | Phase 10 expected SHA-256 | Current SHA-256 |
|---|---|---|
| `data/processed/forecasting/data_suitability_assessment.json` | `296b79dc63b57bd43e6695c6ca3a41699a1c77dc2ccfa34c7e25be7805ed854c` | `562d8629d43189ecee019f23173e4fc25617f50d3b3c2677bf5026d7d955e41f` |
| `data/processed/forecasting/model_metadata.json` | `14150aaacbdb9a414673f0708d64eaa8584cbee39cad0423347e3d25a381c857` | `55411a1e4f5707bb92060054baff548ba0fa4427ead24b19126af3960fbbf688` |

The files and manifest were not restored, regenerated, or edited to force a hash match. The full backend suite above passed without changes to these files.

## Files changed

- `frontend/src/App.tsx` — remove synthetic operational views and enforce measured provenance gates.
- `frontend/src/realDataPolicy.js` and `.d.ts` — shared display eligibility rules and TypeScript declarations.
- `frontend/tests/real-data-policy.test.mjs` — policy tests for observations, model registry, inference, evaluation and Copilot.
- `frontend/tests/dashboard.e2e.mjs` — browser assertions for unavailable states, no synthetic displays, advisory SteamGuard language and selected source-model endpoint requests.
- `API_DOCUMENTATION.md` — replace the stale statement that synthetic panels remained a frontend follow-up.
- This report.

No CSS, backend, raw dataset, model, or processed artifact was changed.

## Remaining limitations and final status

- No operational page was inspected in a live browser; page rendering, navigation behavior, charts, filters, loading/error states and mobile layout remain unverified.
- No browser network response was captured, so API payload leakage is not independently checked end-to-end.
- Docker service health, API health, and frontend-to-backend behavior could not be tested.
- TestClient suites timed out before the first result; the remaining 121 backend tests passed.
- The two documented Phase 10 hash mismatches remain.

**Final status: FAIL.** The source changes and available automated tests pass, but Phase 2.1 completion requires browser rendering and network-level checks that this environment could not perform. No Phase 3 work was started.
