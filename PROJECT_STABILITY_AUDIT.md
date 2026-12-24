# ThermoGuard AI — Project Stability Audit

**Audit scope:** complete working tree, backend/frontend structure and configuration, test suites, Phase 3–10 artifacts, `.venv` dependency resolution, actual local HTTP startup, database health behavior, CORS, and Docker availability.

**Audit state:** repository inspection, targeted regression check, backend/frontend tests and live HTTP checks complete. The root/backend dependency mismatch is corrected and covered by a regression test. PostgreSQL/Docker runtime and browser-console validation remain blocked by unavailable local services/tooling.

## Repository and environment snapshot

- Root code is under `backend/app`; the frontend is under `frontend/src`; data acquisition, audits, mappings and processing are under `datasets/` and `data/`.
- The current Git branch has no commit (`main` is unborn); the repository files are untracked. A saved pre-redesign source snapshot was used to preserve the restored frontend. Avoid destructive Git operations.
- Backend modules present: digital twin, SteamGuard, ThermoSync, forecasting, optimisation and Copilot. API entrypoint is `backend/app/main.py`; database setup is `backend/app/db/session.py`; ORM models are in `backend/app/models/entities.py`; Alembic files are under `backend/alembic/`.
- Frontend is React/TypeScript/Vite with Recharts, Lucide and Tailwind. Navigation is the existing in-app view selector (eight views), not URL routing. API requests use `frontend/src/api.js`; charts remain lazy-loaded.
- `DATABASE_URL` and `CORS_ORIGINS` were not set in the process environment and no root `.env` file was present. Pydantic settings therefore use the local-development defaults in backend configuration.
- `.venv\Scripts\python.exe` resolves to `D:\Thermoguard AI\.venv\Scripts\python.exe`. Uvicorn, FastAPI, SQLAlchemy, psycopg, Alembic, pydantic-settings, httpx and openpyxl are installed there; `pip check` reported no broken installed requirements. Installed backend package versions match `backend/requirements.txt`.
- Docker CLI is installed, but Docker Desktop’s Linux engine pipe is absent. The local service-manager query was denied; no listener appeared on TCP 5432 and the actual API database health check returned 503.

## Findings

| ID | Classification | Module / location | Root cause and evidence | Recommended correction | Dependencies / risks | Status |
|---|---|---|---|---|---|---|
| STAB-01 | **High** | Root `requirements.txt`; `backend/requirements.txt` | The root manifest omitted `psycopg` and pinned overlapping backend packages to different versions. Installing it could produce a backend stack inconsistent with the dedicated manifest. The active `.venv` was correct. | Synchronized all backend pins in the root manifest and added a regression check for manifest parity and use of `.venv`. | Reinstall only when intentionally changing the environment; use the project interpreter. | Fixed; focused regression tests pass. |
| STAB-02 | **High** | PostgreSQL service / `DATABASE_URL` / `/api/v1/health` | PostgreSQL is not reachable locally. A live API process starts and all report-backed routes work, but `/api/v1/health` returns 503 with database unavailable. Docker cannot start the configured PostgreSQL service because its daemon is unavailable. Database migrations and SQLAlchemy connectivity therefore cannot be validated against PostgreSQL in this environment. | Start PostgreSQL (or Docker Desktop) and configure a local `DATABASE_URL`; run Alembic and a `SELECT 1` check. Preserve PostgreSQL as the database; do not substitute SQLite. | Requires an available PostgreSQL server or Docker engine and credentials supplied by the operator. | Unresolved environment blocker. |
| STAB-03 | **Medium** | `.env.example`, `docker-compose.yml`, `backend/app/core/config.py` | Development credentials are used as fallback defaults. This is convenient for local demonstration but unsuitable as a production secret. No credential was printed by this audit. | Keep the fallback clearly limited to local development; use a private `.env`/deployment secret and a non-default password outside development. | Changing the default can break local Compose unless the API DSN and database password remain aligned. | Documented; no production deployment is configured. |
| STAB-04 | **Medium** | Git working tree | The branch has no commit history and the whole project appears untracked. Changes cannot be reviewed or reverted through normal commit history; prior saved tree objects were needed to restore the frontend. | Create a reviewed initial commit/backup in the project’s normal version-control workflow before further broad changes. | Commit creation is intentionally outside this audit; protect the current uncommitted project state. | Unresolved repository-management issue. |
| STAB-05 | **Low** | `frontend/package.json` | Several dependencies are declared as `latest`. The committed lockfile makes `npm ci` deterministic today, but regenerating the lockfile can select new major versions without source changes. | Pin explicit compatible ranges when dependencies are next intentionally upgraded. | Avoid changing the restored frontend or lockfile during stabilization without a demonstrated compatibility issue. | Improvement opportunity; current `npm ci` lockfile is present. |
| STAB-06 | **Low** | `backend/app/main.py`, `docker-compose.yml` | Compose waits for the database before starting the API, but the API has no Compose healthcheck and the web service waits only for API process start. This may expose a brief startup window before API readiness; no persistent failure was observed in local process startup. | Add healthchecks/readiness dependencies if container deployment is enabled and startup races are observed. | Docker engine unavailable; runtime behavior cannot be confirmed here. | Improvement opportunity, not a verified runtime defect. |
| STAB-07 | **Low** | Browser verification | The frontend build and HTTP development-server response pass, but a browser with inspectable console was not available in this environment (the configured computer-use runtime previously failed to initialize). | Perform browser-level console, navigation, and responsive checks on a machine with browser automation/inspection available. | No change to the existing frontend design is needed for this check. | Partially verified; browser console remains unverified. |

No critical defect was demonstrated. No issue was inferred solely from a possible enhancement; improvement-only items are separated above.

## Baseline verification

- Backend and cross-phase suite: **54/54 tests passed** with `.venv\Scripts\python.exe -m unittest discover -s tests -v` (includes two stability regression checks).
- Frontend: **3/3 tests passed** with `npm test`; `npm run build` passed and retained the restored chart split (initial JS 263.8 KB, deferred charts 449.2 KB uncompressed).
- Actual local startup: `.venv` Uvicorn process served the frontend and API. The frontend root returned HTTP 200; all 15 sampled module/report GET endpoints returned HTTP 200; CORS preflight allowed `http://localhost:5173`.
- Database health: HTTP 503 / `database: unavailable`, consistent with the absent PostgreSQL listener.
- Docker: `docker compose config` parses successfully (previously checked); Docker engine connection fails because the Desktop Linux engine pipe is unavailable. No Docker runtime pass is claimed.
- Phase 3–10 artifacts: the Phase 10 validation record covers 50 raw/Phase 4–8 files. Final hash comparison found **50/50 present and unchanged**. No Phase pipeline or report regeneration was performed during this audit; Phase 9/10 outputs remain outside that recorded 50-file set and were not written by the test/build commands.

The project environment does not have the `pytest` package. Tests are intentionally run with the repository's existing `unittest` suite; invoking `python -m pytest` fails with `No module named pytest` and is not the project's documented test command.

## Correct backend launch command

From the repository root, explicitly select the project interpreter and add the backend package directory to imports:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

The `app` package lives in `backend/app`, so invoking system `uvicorn` or running `uvicorn app.main:app` from the repository root without `--app-dir backend` can produce `ModuleNotFoundError: No module named 'app'`. The correct command above was exercised successfully.
