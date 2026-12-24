# Phase 16 — Initial Performance Baseline

Captured before Phase 16 implementation changes on 2026-12-20. No performance code has been changed yet. Measurements are local development checks on this Windows workspace; treat them as a reproducible directional baseline, not production capacity claims.

## Environment and method

- Backend interpreter: project `.venv\Scripts\python.exe`; FastAPI TestClient with repeated, warm local calls.
- Browser: Google Chrome 158.0.8127.108 headless, Playwright Core, 1440×1000 CSS viewport, Vite development server.
- Frontend build: Vite 7.3.8 production build.
- Raw inputs were read-only. The 2.7 MB UCI steel CSV was used for verified series reads. No large Phase 4 pipeline was rerun.
- API timing table: four sequential requests per route, `perf_counter`; median and maximum observed shown. Four samples are too few for a stable p95 estimate, so no p95 claim is made.
- Process CPU/working set: Windows `Get-Process` around five OpenML model-next API calls.
- Python allocation peak: `tracemalloc` around direct one-shot function calls. It excludes native allocations.
- `psutil` is not installed. Browser heap was read from Chromium `performance.memory` (available in this browser).

## Frontend

| Measurement | Baseline |
|---|---:|
| Initial application JavaScript | 278.13 kB raw; 86.10 kB gzip |
| Lazy chart chunk | 473.33 kB raw; 134.66 kB gzip |
| Initial full page load to `networkidle` in Vite dev | 5,301 ms |
| API requests during initial mount | 24, including Overview child-series calls and duplicate health calls |
| Browser JS heap after initial load | 28.32 MB |
| Nav click to destination heading | SteamGuard 218 ms; ThermoSync 57 ms; Forecasting 60 ms; Optimisation 92 ms; Data Quality 136 ms; Copilot 46 ms; Digital Twin 130 ms |

Vite development mode contributes extra React refresh/runtime modules and is not representative of production bundle transfer. Production asset sizes are measured separately above.

## Backend/API

| Route/operation | Median ms | Max observed ms |
|---|---:|---:|
| Dataset catalogue | 9.84 | 28.14 |
| UCI verified series tail (120 rows) | 318.40 | 379.09 |
| OpenML source model next inference | 780.45 | 820.92 |
| UCI source model next inference | 953.90 | 1,171.92 |
| Optimization scenario comparison | 6.40 | 7.28 |
| Recovery-enabled allocation API | 5.95 | 6.02 |
| Report-grounded Copilot request | 14.12 | 16.58 |

These include local ASGI/TestClient and response serialization overhead. `read_canonical_series` directly took 254.33 ms median in three calls; one traced call allocated a 11.22 MB Python peak. The API server process used 227.7 MB working set before five inference requests and 227.1 MB after. Its cumulative CPU time advanced 5.69 seconds during the five calls. This is process-level observation, not isolated CPU time per inference.

## Bottlenecks identified from measurement and code inspection

1. Every canonical series read rehashes, parses, sorts and counts the full CSV, even for a 120-row tail. This is the measured ~0.25–0.32 s path and ~11.22 MB traced Python allocation.
2. Every model inference rehashes and deserializes its model artifact, then requests the final 12 values through the full-file series parser. Inference endpoints measured ~0.78–0.95 s median.
3. Dashboard mount requests reports for all pages in parallel before those pages are visited (24 actual API requests including child/duplicate calls). The app already has a five-second GET cache and a lazy chart chunk.
4. The standard-library allocation solver is already fast for the current synthetic scenario (1.45 ms direct call median; 5.95 ms API allocation median). No solver bottleneck was found at current scenario sizes.
5. Copilot report retrieval measured ~14 ms median; no evidence supports adding a retrieval cache or changing answer scope.

## Not measured / limitations

- No controlled concurrent load/throughput benchmark or production server was available; no throughput or statistically meaningful P95 is claimed.
- No process-wide CPU sampler or native allocation profiler is installed. Test conditions did not include a sustained navigation/leak soak.
- The source data and models are small/local compared with a live industrial telemetry workload; results do not predict production capacity.
- Component render counts were not instrumented; no render-frequency optimization is proposed without evidence.
- Database was unavailable, so DB query performance is inapplicable to the current report-backed API paths.
