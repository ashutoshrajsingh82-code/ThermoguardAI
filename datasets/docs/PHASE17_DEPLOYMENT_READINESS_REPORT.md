# Phase 17 — Deployment Readiness & System Hardening Report

**Status: PARTIALLY VALIDATED — not deployment-ready.** Configuration and code-level hardening are implemented, and several clean-install, static, route-function, and regression checks pass. Docker runtime, live database recovery, and Chrome end-to-end checks are not validated because the managed environment cannot access Docker Engine or local TCP sockets.

## 1. Initial audit and blockers

| Priority | Finding before changes | Evidence / impact |
|---|---|---|
| Critical | The frontend container ran `npm run dev`, not a production build. | The production-style Compose stack exposed the Vite development server. |
| Critical | The backend image omitted `data/raw`, while dataset integration resolves raw inputs relative to the project root. | Dataset catalogue/series APIs could report files missing in a container even when files existed on the host. |
| High | Compose made API startup depend on a healthy database and ran migrations in the API start command. | PostgreSQL outage prevented otherwise file-backed report/model functionality from starting. |
| High | Settings embedded a development database password fallback, and Compose silently used the same fallback. | A committed credential was used without explicit operator configuration. |
| High | SQLAlchemy connection and pool waits had no explicit bounds. | Database health could wait on default driver/pool timeouts. |
| High | Alembic config paths were relative to the current working directory. | Running the documented command from the repository root failed because the project path contains a space and the version file could not import `app`. |
| Medium | Frontend direct dependency declarations used `latest`/ranges while the lockfile held concrete installed versions. | `npm ci` could use the lock, but the manifest itself did not clearly communicate the verified direct versions. |
| Medium | Python 3.13 was the documented local interpreter while the backend image used Python 3.12. | Local and container runtimes were inconsistent. |
| Environment blocker | Docker CLI existed, but the Docker Desktop Linux engine named pipe did not. | Compose can be statically validated; image builds and container startup cannot be claimed. |
| Environment blocker | Local socket creation is denied by the managed Windows sandbox. | TestClient and browser runs requiring local sockets are blocked before request handling. |

The existing schema migration is present. Existing API report/data/model endpoints are file-backed and do not depend on SQLAlchemy. PostgreSQL is currently used for an explicit health check and the persistence contract; there is no active route that writes industrial data.

## 2. Changes implemented

### Configuration and database

- The committed PostgreSQL password fallback was removed from backend settings and `alembic.ini`. `.env.example` leaves the required Compose password blank, and Compose rejects it until an operator supplies a value.
- `DATABASE_URL` is optional for local file-backed operation. When absent, the API can start without creating a database engine and database readiness reports HTTP 503/degraded. A configured DSN is validated to use `postgresql+psycopg://`.
- Database connection and pool timeouts are bounded (three seconds by default, configurable from one to 30 seconds).
- Added `GET /api/v1/health/live` for API process liveness, independent of PostgreSQL. Existing `/api/v1/health` continues to report database readiness and does not falsely report success.
- Alembic script/import paths now resolve relative to the config and migration files. The migration graph can be inspected from the repository root without connecting to a database. Migration execution remains explicit and does not drop/reset a volume.

### Containers and data paths

- The backend image now uses Python 3.13 and dependency installation is cached by copying `backend/requirements.txt` before application code.
- The frontend image is multi-stage: Node 22 runs `npm ci` and Vite production build; Nginx serves the built SPA.
- Nginx proxies browser `/api/` requests to the Compose API service. The Compose browser API base is same-origin `/api/v1`.
- Compose mounts `./data/raw` read-only at `/app/data/raw`; the image build context excludes raw files. The backend image retains the checked-in processed reports/model artifacts and audit/mapping inputs used by current APIs.
- API, frontend, and PostgreSQL have separate health checks and restart policies. API health is liveness; PostgreSQL health is `pg_isready`; the frontend health check is the Nginx root page.
- Compose binds published ports to host loopback by default. PostgreSQL data remains in the persistent `postgres_data` volume.
- A `migrate` service is available under the `tools` profile. The API starts without waiting for migrations or DB readiness, preserving degraded file-backed operation. Deployment instructions explicitly run the migration when PostgreSQL is healthy.

### Dependency and documentation

- Frontend direct dependency versions now match the committed lockfile exactly; clean installs use `npm ci`.
- Python application dependencies remain in the existing pinned `backend/requirements.txt`; the root requirements file is documented as a broader development environment snapshot.
- `.dockerignore` excludes raw files, `.env`, and Phase validation working directories. `.gitignore` excludes the new Phase 17 validation scratch directory.
- Added [DEPLOYMENT_GUIDE.md](../../DEPLOYMENT_GUIDE.md) and updated README, startup, environment, database, architecture, and API docs.
- No frontend stylesheet, theme, colour, spacing, card/chart style, or page layout was changed. The existing dashboard design, including the user-requested removal of the demonstration banner, is preserved.

## 3. Architecture decisions and boundaries

- Raw data stays outside the image to avoid packaging large/public source files; Compose provides a read-only host mount. A fresh clone may need its separately documented dataset provisioning step before dataset-backed APIs become available.
- Processed reports and Phase 14 models are included because existing dashboard and model endpoints consume them. Missing reports/models continue to return explicit unavailable errors.
- PostgreSQL is not a hard dependency for the current file-backed report routes. It remains a separately reported service and is required for schema/migration and future persistence operations.
- Health checks do not hash datasets or deserialize models on every probe. Dataset provenance and model readiness remain on their existing endpoints; performance runtime still reports unavailable API latency and memory.
- No raw dataset, model, optimization algorithm, forecast target gate, synthetic-data label, or Phase 4–16 protected output was intentionally changed.

## 4. Validation evidence

### Passed

- Python runtime: project `.venv` Python **3.13.4**; `pip check` reported no broken requirements.
- Deployment and configuration regression tests: **8 passed**. They cover bounded DB settings, supported DSN scheme, liveness independence, degraded health responses without connection details, and Alembic graph resolution from the project root. Existing stability configuration tests also passed.
- Backend non-HTTP suite: **67 passed**, with 600 existing NumPy/joblib deprecation warnings. Four TestClient-based API modules were excluded because their event-loop startup is blocked as documented below.
- Frontend clean lockfile install in an isolated temporary directory: `npm ci` installed **126 packages**, audited 133 packages, and reported zero vulnerabilities. `npm ls --depth=0` lists all 13 expected direct dependencies at the pinned versions.
- Frontend tests: **6 passed**.
- Frontend TypeScript/Vite production build: **passed**. CSS 23.58 kB (6.14 kB gzip); app JS 285.63 kB (87.87 kB gzip); lazy chart JS 474.03 kB (134.81 kB gzip).
- Compose static configuration: `docker compose config --quiet` passed when supplied a temporary non-empty password; no real secret was written to repository files.
- Alembic history: repository-root command successfully resolved `<base> -> 0001_initial (head)` without connecting to a database.
- Direct read-only route-function smoke checks passed for dataset catalogue, a checksum-verified UCI electricity series row, model status and one-step UCI inference, system overview, insufficient verified forecast target, optimization scenarios, Copilot report retrieval, and performance historical/runtime statuses. These are direct Python calls, not HTTP or browser integration tests.
- Phase 10 manifest verification: **80/80 raw files match**, and **122/124 total protected files match** (42/44 non-raw). No files were missing.

### Blocked or not verified

- Full backend pytest run collected **95 tests** and was bounded by a 20-second watchdog. It stopped at `tests/test_api_phase9.py::Phase9ApiTests::test_candidate_reports_retain_limitation_and_schema`, before the first TestClient request could be handled.
- Root cause is the managed sandbox’s local socket restriction during Python 3.13 Windows Proactor event-loop startup. The trace blocks in `_make_self_pipe` → `_fallback_socketpair` → `socket.accept`, invoked by AnyIO’s TestClient portal. A minimal ASGITransport check showed the same loop-startup block. This is before the app handler and unrelated to PostgreSQL; direct route tests are not represented as an ASGI substitute.
- Docker Engine is unavailable: Docker CLI reports the missing `dockerDesktopLinuxEngine` named pipe. `docker compose config` is static validation only; Docker image builds, Compose startup/shutdown, health recovery, and database migration against PostgreSQL were not run.
- Local TCP requests are denied by the sandbox, so fresh Uvicorn HTTP smoke tests and Chrome desktop/mobile integration/screenshot capture were not possible. Existing Phase 16.1 screenshots are prior evidence, not current Phase 17 captures.
- A clean temporary `npm ci` succeeded. An in-place `npm ci` in the active `frontend` directory hit Windows `EPERM` unlinking `frontend/node_modules/lightningcss-win32-x64-msvc/lightningcss.win32-x64-msvc.node`, including on elevated retry. The underlying Windows file-lock/permission cause was not established. Missing dependency files were restored additively from the verified clean install without overwriting existing files; afterward `npm ls`, frontend tests, and the production build passed. A clean in-place reinstall remains unverified until the OS permits unlinking that file.
- A fresh Python virtualenv install was not attempted because package-index network access is restricted; validation used the project `.venv` and a clean `pip check`.

## 5. Integrity and remaining hash differences

The Phase 10 manifest remains unchanged. The same two forecasting outputs remain the only protected mismatches:

| File | Phase 10 expected SHA-256 | Current SHA-256 |
|---|---|---|
| `data/processed/forecasting/data_suitability_assessment.json` | `296b79dc63b57bd43e6695c6ca3a41699a1c77dc2ccfa34c7e25be7805ed854c` | `562d8629d43189ecee019f23173e4fc25617f50d3b3c2677bf5026d7d955e41f` |
| `data/processed/forecasting/model_metadata.json` | `14150aaacbdb9a414673f0708d64eaa8584cbee39cad0423347e3d25a381c857` | `55411a1e4f5707bb92060054baff548ba0fa4427ead24b19126af3960fbbf688` |

Both current values match the already documented Phase 15.2 findings. Tests and route smoke checks did not modify `data/processed/`; no raw file or protected artifact was restored, regenerated, or rewritten.

## 6. Remaining deployment limitations

- Docker runtime and full clean-machine startup are still unverified. Do not mark this project production-ready based on Compose syntax/build configuration.
- PostgreSQL migration execution, outage/recovery, and volume persistence need a Docker-enabled environment.
- Chrome page-by-page, desktop/mobile, and screenshot checks need a browser environment with local socket access.
- Some raw files are separately provisioned and excluded from the container image. Dataset APIs will report unavailable until those inputs are present at the documented paths.
- Python direct dependencies are pinned, while the Python manifest is not a complete cross-platform transitive lock. Docker base images use floating supported tags rather than immutable digests.
- The application has no user authentication and no real industrial telemetry/control connection. Network exposure requires a separately designed authentication/TLS boundary.
- The two forecasting hashes remain mismatched by design and are disclosed above; no forecast is reinterpreted as plant thermal demand.

**Phase 17 is not complete under its acceptance criteria.** Use [DEPLOYMENT_GUIDE.md](../../DEPLOYMENT_GUIDE.md) for setup instructions, then repeat the blocked Docker, PostgreSQL, HTTP, and browser checks in an unrestricted clean environment before making a deployment-readiness claim.
