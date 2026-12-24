# Phase 15.2 — Final Integrity, Database and Visual Baseline

**Result: Phase 15.2 checks completed; Phase 15 is not declared fully validated.** The two forecasting hash differences have a reproducible source and exact backups. Raw data is intact, regression tests pass, and a new visual baseline is established. Historical before/after visual preservation cannot be determined, the two files still differ from the Phase 10 hashes, and PostgreSQL remains unavailable for database-backed health/migrations.

## Protected forecasting files

The Phase 10 `preserved_sha256` manifest records these values:

| File | Phase 10 expected / Phase 12 backup | Current SHA-256 | Current file status |
|---|---|---|---|
| `data/processed/forecasting/data_suitability_assessment.json` | `296b79dc63b57bd43e6695c6ca3a41699a1c77dc2ccfa34c7e25be7805ed854c` | `562d8629d43189ecee019f23173e4fc25617f50d3b3c2677bf5026d7d955e41f` | Valid against current evidence inputs; hash differs from Phase 10 |
| `data/processed/forecasting/model_metadata.json` | `14150aaacbdb9a414673f0708d64eaa8584cbee39cad0423347e3d25a381c857` | `55411a1e4f5707bb92060054baff548ba0fa4427ead24b19126af3960fbbf688` | Valid against current environment; hash differs from Phase 10 |

Both `.phase12_tmp/pre_phase12_processed/forecasting/` copies match the Phase 10 hashes exactly. There is no committed Git history for these files: Git reports them as untracked and `git log` contains no file history. No backup was copied over either current file, no forecasting artifact was regenerated in this phase, and the manifest was not edited.

### Cause

`tests/test_forecasting.py::test_production_pipeline_blocks_unverified_target` called the production `build()` function twice. That function writes its JSON outputs directly into `data/processed/forecasting/`, so the test refreshed that directory during the earlier full backend run. The common last-write time of the forecasting report set is consistent with that run.

The generated differences are deterministic consequences of current inputs, rather than malformed JSON or an unexplained byte edit:

- The suitability report changed `openml_41170.compatibility_matrix_claim` from `direct` in the Phase 12 backup to `none`, matching the current `datasets/audits/compatibility_matrix.json`. OpenML files are present now, but no local verified steam-demand mapping exists.
- Model metadata changed `machine_learning.dependencies_available.sklearn` from `false` to `true`; the production pipeline obtains this field from `importlib.util.find_spec()` in the active environment. `evaluated` remains false, and no demand model was trained.

These current reports are internally valid for the present audit matrix and `.venv` dependency state. Their mismatch against the Phase 10 preservation snapshot remains explicit. The test was fixed to patch the pipeline output directory to a temporary directory, so subsequent test runs do not rewrite protected reports.

## Database and service health

- At Phase 15.2, backend settings and Compose used a local development database credential fallback and API startup was coupled to PostgreSQL migration. Phase 17 removes that committed fallback, allows the file-backed API to start without a database, and separates explicit migration execution from process startup.
- No PostgreSQL listener was present on `127.0.0.1:5432`. Docker Compose could not contact the Docker Desktop Linux engine (`dockerDesktopLinuxEngine` named pipe missing). A local service inventory could not be read in the restricted session. No database migrations could therefore be applied or verified.
- The application currently has one Alembic migration (`0001_initial`), which creates the SQLAlchemy model metadata. Migration status against a live database remains unknown.
- The database is not used by the implemented report-backed API endpoints: the DB engine is imported by the app, and `/api/v1/health` performs the database `SELECT 1`; route inspection found no endpoint dependency on `SessionLocal`/`get_db`. Thus PostgreSQL is optional for the current file-backed dashboard and model/report calls, but required for a healthy database check and for the provided Compose startup flow.
- The health endpoint correctly returns HTTP 503 with `{"status":"degraded","database":"unavailable"}` when PostgreSQL cannot connect. The dashboard previously converted this into “unavailable / unknown”; the Overview health fetch now preserves and displays the actual degraded body without concealing the HTTP 503. A backend test verifies that behavior and that the file-backed Overview still returns HTTP 200 while the DB is down.

No PostgreSQL service was installed or started, and no database credentials were changed. Database-backed health and migrations remain unavailable due to the missing local service and Docker engine.

## New visual baseline

Current verified Chrome screenshots are stored separately from test-generated captures in [`frontend/visual-baselines/phase15_2`](/D:/Thermoguard%20AI/frontend/visual-baselines/phase15_2). It contains desktop screenshots for Overview, SteamGuard, ThermoSync, Forecasting, Optimisation, Data Quality, Copilot and Digital Twin, plus a mobile Overview screenshot. `baseline_manifest.json` records PNG pixel dimensions and SHA-256 checksums; `README.md` records the capture environment.

- Browser: Google Chrome 158.0.8127.108, headless, Playwright Core.
- Viewports: desktop 1440×1000; mobile 390×844.
- Capture mode: full page. PNG height may exceed viewport height.
- Browser integration run: actual React app served by Vite; API served using the project `.venv`.

This is a new current-state baseline for future checks. There is no pre-Phase 15 screenshot or committed frontend revision to compare against, so it does **not** prove historical visual preservation.

## Final regression and smoke results

| Validation | Result |
|---|---|
| Backend: `.venv\Scripts\python.exe -m pytest -q tests` | **85 passed**, 0 failed, 10.50s; 2,003 dependency deprecation warnings |
| Frontend: `npm test` | **6 passed**, 0 failed |
| Real Chrome: `npm run test:browser` | **Passed**; 8 desktop pages plus mobile Overview, no uncaught page errors or failed requests, no mobile horizontal overflow (390px scroll width) |
| Frontend production: `npm run build` | **Passed**; TypeScript and Vite production build succeeded |
| Database health | **503 degraded/unavailable**, expected with no local PostgreSQL; simulated outage regression test passed and file-backed Overview remained HTTP 200 |
| Raw-file integrity | **80/80 SHA-256 matched** the Phase 10 manifest |
| Protected Phase 10 artifacts | **122/124 matched**; the two listed forecasting reports remain mismatched and explained above |

Direct `.venv` API smoke checks returned: dataset catalogue 200; verified UCI series tail 200 (`REAL_MEASURED`); trained OpenML model inference 200 (`MODEL_PREDICTION_AVAILABLE`, `REAL_MEASURED`); optimization allocation 200 (`DIGITAL_TWIN_SYNTHETIC`); valid optimization what-if 200 (`DIGITAL_TWIN_SYNTHETIC`); invalid what-if 422; Copilot synthetic what-if 200 (`DIGITAL_TWIN_SYNTHETIC`). Database health returned the expected 503 degraded response. The backend suite also covers model inference, provenance, API schemas, invalid requests and simulated database failure.

The forecasting production-output test now redirects output to a temporary directory. The complete backend suite and direct smoke calls were run after that change; the post-run integrity check still showed the same two mismatches, with all 80 raw files unchanged.

## Remaining limitations and status

- The two current forecasting reports are valid regenerated outputs for newer inputs/environment, but remain different from the Phase 10 snapshot. Preserving both the current valid reports and the original expected hashes means this report records rather than hides the mismatch.
- Database startup and migrations were not verified because Docker Desktop’s Linux engine and a local PostgreSQL listener are unavailable. The file-backed dashboard works in degraded database state; the Compose deployment path remains blocked until PostgreSQL is available.
- The visual baseline now exists, but historical screenshots/Git state needed to assess prior styling changes do not.
- The platform remains a static-report/local-model application, not a live plant connection. The current dataset evidence still does not provide a verified plant thermal-demand target.

**Phase 15 is not fully validated.** Current backend/frontend/browser/build checks pass, and raw data integrity is confirmed. Full validation cannot be claimed without a historical visual comparison and resolution/acceptance of the two protected processed-file hash deviations; database-backed deployment startup is also unverified.
