# Phase 16 — ThermoGuard AI Performance and Efficiency Optimisation

**Status: measured optimizations implemented and regression-checked.** The dashboard styling and CSS output are unchanged. Warm series reads, repeat model inference and initial dashboard data loading improved in local measurements. The model cache uses more resident memory; that trade-off and benchmark limits are recorded below. No raw data, trained model, algorithm output, or protected manifest was modified.

## Baseline

The pre-change measurements and method are retained in [PHASE16_PERFORMANCE_BASELINE_REPORT.md](PHASE16_PERFORMANCE_BASELINE_REPORT.md). The comparison used the project `.venv`, local TestClient/ASGI requests, Google Chrome 158.0.8127.108 at 1440×1000, and Vite development mode. API timings used four sequential samples per route; the sample count is not sufficient for a meaningful p95 or throughput estimate.

## Bottlenecks and changes

### Canonical time-series retrieval

Before the change, each request rehashed, parsed, sorted, and summarized the complete CSV even when only a small tail was requested. The measured UCI series-tail API median was 318.40 ms; direct adapter median was 254.33 ms with 11.22 MB peak Python allocation during a call.

`backend/app/modules/data_integration/service.py` now keeps a bounded LRU of parsed rows and summary information (maximum four entries). The key includes the absolute source path, file size, modification time, verified source SHA-256, timestamp/field schema, and parser version. The source file is still SHA-256 checked on every public read before cached parsed rows are used. A changed source hash or parser/schema key cannot reuse the old parse. API pagination, chronological ordering, missing/duplicate counts, source timestamps, values, units and provenance are unchanged.

| UCI series tail, limit 120 | Before median | After warm median | Change |
|---|---:|---:|---:|
| API route | 318.40 ms | 7.28 ms | 97.7% lower (43.7×) |
| Direct adapter | 254.33 ms | 2.75 ms | 98.9% lower (92.5×) |
| Traced Python peak allocation | 11.22 MB | 2.01 MB | 82.1% lower for the measured warm call |

The cache retains parsed row objects, so warm speed comes with bounded resident memory. These measurements are for the current 35,040-row UCI file and small OpenML series, not a large telemetry store.

### Model inference

Before the change, `predict_next` checked a model hash and deserialized the joblib artifact for every request. `score_lbnl` did the same. `backend/app/modules/model_development/pipeline.py` now caches up to two verified model bundles. Cache identity includes artifact path, expected model SHA-256, size and modification time. On a cache miss the artifact hash is checked before deserialization. A changed file fingerprint misses cache and is reverified. No model was retrained and estimator configuration or preprocessing was changed.

| Model-next API | Before median | After warm median | Change |
|---|---:|---:|---:|
| OpenML steam-output source model | 780.45 ms | 26.34 ms | 96.6% lower (29.6×) |
| UCI electricity source model | 953.90 ms | 25.49 ms | 97.3% lower (37.4×) |

Direct warm inference was 11.32 ms (OpenML) and 9.58 ms (UCI) across six repeated calls. These remain source-specific historical one-step predictions, not plant demand forecasts. Existing model metrics and model artifact hashes were not changed.

The two loaded model bundles have a material memory cost. In a fresh local API process, working set increased from 197.4 MB to 331.3 MB after the OpenML and UCI models were loaded, a 133.9 MB increase including cached series data and normal runtime allocations. The cache is limited to two entries; access to a third model evicts the least-recently-used model and can require a later reload. The measured warm-latency gain should be evaluated against this per-worker memory cost before deploying many API workers.

### Frontend request and render work

`frontend/src/App.tsx` now requests the report group for the active page rather than fetching every page’s reports on initial mount. Existing sections and controls remain; moving to a page loads its required reports, while the existing five-second GET cache and in-flight deduplicator remain in use. Concurrent health requests share one in-flight request. SteamGuard’s derived signal list and filtered event arrays now use `useMemo`, so unrelated renders do not repeat those event-list calculations.

| Chrome/Vite dev measurement | Before | After | Change |
|---|---:|---:|---:|
| Initial page to `networkidle` | 5,301 ms | 2,372.8 ms | 55.2% lower |
| Initial API requests | 24 | 8 | 66.7% fewer |
| Mobile Overview document width at 390px | 390px | 390px | No overflow |

Initial load is measured to `networkidle` under the same viewport/browser and local development setup. It is not a production Lighthouse score. Page navigation-to-heading measurements after the change were SteamGuard 62 ms, ThermoSync 149 ms, Forecasting 50 ms, Optimisation 189 ms, Data Quality 69 ms, Copilot 108 ms, and Digital Twin 47 ms. These heading timings do not measure completion of each page’s background API calls, and no claim is made that every transition became faster.

The production app chunk changed from 278.13 kB raw / 86.10 kB gzip to 278.69 kB / 86.25 kB. The lazy chart chunk remained 473.33 kB / 134.66 kB gzip. CSS remains the exact same Vite asset (`index-B35O7Pxr.css`, 23.56 kB / 6.13 kB gzip). The chart chunk remains separate; no new UI framework or dependency was added for Phase 16.

### Areas measured but not changed

- Optimization scenario computation was already about 1.45 ms direct and 5.95 ms through the API in the baseline sample. Its algorithm was not changed; existing constraints and deterministic behavior remain in place.
- Copilot retrieval was about 14.12 ms API median. No measured need justified context caching or reducing source/limitation content.
- The dataset catalogue was about 9.84 ms median. It was not an observed bottleneck.
- Phase 4 CSV/XLSX processing is not rewritten: its pipeline reads are deterministic and output-sensitive, and a broad rewrite risked changing handling of timestamps, rows, mappings, or artifacts. No Phase 4 artifact was regenerated. The only data-path optimization is the verified canonical-series read cache described above.
- No async conversion or database query change was made. Report-backed routes are synchronous file reads; PostgreSQL is unavailable, and there is no measured database workload.

## CPU, memory, and benchmark limits

The prior process-level baseline observed 5 OpenML inference calls advancing cumulative worker CPU time by 5.69 seconds with working set approximately 227.7 MB before and 227.1 MB afterward. This is not an isolated per-request CPU profile. The new cache changes retained model memory as described above. Direct warm Python allocation was measured with `tracemalloc`, which does not include native NumPy/scikit-learn allocations.

No controlled concurrent throughput test, stable P95, sustained long-session leak soak, native allocator profile, or production deployment test was available. `psutil` is absent. The source workload is a small static local dataset and cannot establish capacity for industrial telemetry volumes. Measurements therefore describe this environment and these inputs only.

## Files changed

- `backend/app/modules/data_integration/service.py` — fingerprinted bounded parse cache.
- `backend/app/modules/model_development/pipeline.py` — verified bounded model bundle cache.
- `frontend/src/App.tsx` — active-page report fetching, shared in-flight health fetch, and memoized SteamGuard derived event data.
- `frontend/tests/dashboard.e2e.mjs` — initial request budget and browser load/navigation timing reporting.
- `tests/test_data_integration.py` — parsed-series cache reuse contract.
- `tests/test_model_development.py` — repeated inference equivalence, one-load cache check, and artifact-change re-verification.
- `tests/test_forecasting.py` — isolate the pipeline-writing test in a temporary directory so test execution does not modify protected processed reports.

No CSS, raw dataset, trained model, model metric artifact, thermal solver algorithm, or Phase 4–14 processing output was deliberately changed. The two pre-existing Phase 10 protected forecast hash mismatches remain; this work did not alter them.

## Validation

- Backend: `.venv\Scripts\python.exe -m pytest -q tests` — **86 passed**, 0 failed, 6.71 s. The 2,003 Starlette/AnyIO and NumPy/joblib deprecation warnings remain.
- Frontend unit tests: `npm test` — **6 passed**, 0 failed.
- Production frontend: `npm run build` — **passed**; TypeScript and Vite build.
- Real Chrome integration: `npm run test:browser` — **passed** across all 8 desktop pages and mobile Overview; 8 initial API requests; no uncaught page errors, failed requests or mobile horizontal overflow.
- API smoke checks: verified series, model inference, optimization allocation and what-if contracts remain covered by the complete API suite and representative timed API calls. Model predictions from repeated cached calls are equal. Invalid requests and artifact checksum changes remain rejected by tests.
- Solver regression: all existing optimizer feasibility, constraint, and reproducibility tests pass. The solver was not modified.
- Source integrity: **80/80 raw dataset hashes match** the Phase 10 manifest. **122/124 protected hashes match**; the same two previously documented forecasting JSON files differ from Phase 10 and were not overwritten or regenerated.
- Styling: CSS source files are unchanged; the production CSS asset hash/name is unchanged. Visual interaction tests passed, but this is not a historical screenshot comparison.

## Remaining bottlenecks and recommendations

- Cached model and parsed-series objects increase each worker’s working set; measure RSS with intended worker count and production process management before scaling out.
- Cold model requests still deserialize large random forests (~0.9–1.2 s in observed local runs). The optimization primarily benefits repeat calls; avoiding cold latency would require explicit controlled preload/startup policy and its additional worker memory.
- First navigation to Forecasting now performs its model evaluation/inference requests on demand. Initial overview requests are lower, but page-specific data completion was not measured as a comparable before/after metric.
- Full Phase 10 processed hash integrity remains at 122/124, and PostgreSQL/Docker-backed deployment remains unavailable as documented in the Phase 15.2 report.
- Future work should profile under a representative production server and realistic concurrent request mix before introducing disk indexes, Parquet conversion, background tasks, or additional caches.

The current evidence supports lower warm series and inference latency and fewer initial dashboard requests. It does not establish production throughput or that all system bottlenecks have been removed.
