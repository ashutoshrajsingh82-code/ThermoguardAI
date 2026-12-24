# ThermoGuard AI deployment guide

This guide covers the existing read-only dashboard, FastAPI service, PostgreSQL configuration, public datasets, and stored model artifacts. It does not describe an industrial control connection. Phase 6/8 digital-twin scenarios remain synthetic; Phase 7 plant demand forecasting remains gated.

## 1. System requirements

- Windows 11 or a current Linux distribution for local development.
- Python 3.13.x for the backend and data tooling.
- Node.js 22.x LTS and npm 10.x for frontend development.
- Docker Desktop with the Linux container engine and Docker Compose v2 for the production-style container stack.
- PostgreSQL 16 when database connectivity and migrations are required. File-backed report, dataset, and model endpoints can still serve while the database is unavailable.
- Disk space for the repository and the processed model/report artifacts. Raw datasets are mounted from the host and are not baked into the API image.

The frontend lockfile pins its direct dependencies. Use `npm ci`, not `npm install`, for clean installs. Python application direct dependencies are pinned in `backend/requirements.txt`; the root `requirements.txt` is a broader captured development environment and is not required for the API container.

## 2. Repository and environment setup

Clone or copy the repository and open a terminal at its root. Create the Python environment with Python 3.13:

```powershell
py -3.13 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
& .\.venv\Scripts\python.exe -m pip check
```

On Linux, create `.venv` with `python3.13 -m venv .venv`, then use `.venv/bin/python` for all following commands. Install the frontend from its lockfile:

```powershell
Set-Location frontend
npm ci
npm test
npm run build
Set-Location ..
```

The committed application does not contain runtime secret keys. Do not commit `.env`.

## 3. Environment configuration

For Compose, copy the template and set a unique, URL-safe password:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `POSTGRES_PASSWORD` to a non-empty, unique password using URL-safe characters. Compose intentionally fails validation when it is blank. Do not use the template blank value in a deployed stack. The supported settings are:

| Variable | Default / requirement | Purpose |
|---|---|---|
| `POSTGRES_PASSWORD` | Required by Compose | PostgreSQL and API connection password |
| `DATABASE_URL` | Optional for local API-only/file-backed use; Compose sets it | PostgreSQL psycopg DSN; Compose constructs it using the password above |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | `3`, range 1–30 | Maximum wait opening a database connection |
| `DATABASE_POOL_TIMEOUT_SECONDS` | `3`, range 1–30 | Maximum wait for a pooled connection |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated browser origins allowed by FastAPI |
| `LOG_LEVEL` | `INFO` | One of CRITICAL, ERROR, WARNING, INFO, DEBUG |
| `VITE_API_BASE_URL` | Local Vite defaults to `http://localhost:8000/api/v1`; Compose builds `/api/v1` | Browser-visible API base URL, not the internal Docker hostname |

Pydantic validates a configured database DSN scheme, timeout bounds, and log-level value at backend import/startup. The accepted database scheme is `postgresql+psycopg://`. `DATABASE_URL` may be omitted for a file-backed run; PostgreSQL health then returns degraded/unavailable. Configuration errors fail startup rather than being silently ignored. Secrets and connection details are not returned by health endpoints.

## 4. Dataset and model artifacts

### Raw datasets

The API image deliberately excludes raw inputs. Dataset-backed API paths expect the audited files under `data/raw/`; Docker Compose mounts the host directory read-only at `/app/data/raw`. A clean clone may not contain these files because some raw formats are excluded from Git to avoid large accidental commits. Provision the audited sources using the acquisition instructions and exact paths in:

- `datasets/docs/DATASET_INVENTORY.md`
- `datasets/docs/DATASET_ORGANISATION_REPORT.md`
- `datasets/registry/datasets.json`
- `datasets/docs/PHASE11_PATH_COMPATIBILITY_REPORT.md`

Do not run normalization or preprocessing just to start the dashboard. Dataset catalogue and series endpoints explicitly report missing inputs; they do not substitute synthetic values for missing measured datasets. The Compose mount is read-only inside the API container.

### Processed reports and model files

The backend image includes `data/processed/` reports and Phase 14 model files, plus the audit, mapping, and synthetic fixture documents used by the existing endpoints. Model endpoints validate stored artifact/source provenance and checksums. If a required processed report/model is missing or invalid, the endpoint returns an unavailable/integrity error rather than fabricating a fallback. Forecast model IDs represent one-step OpenML boiler-output and UCI electricity source series; neither is a plant thermal-demand model.

Do not regenerate or overwrite the known Phase 10 hash-mismatched forecasting files during deployment. They remain documented in `datasets/docs/PHASE15_2_FINAL_VALIDATION_REPORT.md` and the Phase 16.1 validation report.

## 5. Docker Compose deployment

Docker Compose provides:

- `web`: production Vite build served by Nginx on host port 5173. Nginx proxies `/api/` to the API service, so the browser uses a same-origin `/api/v1` URL.
- `api`: Python 3.13/FastAPI on host port 8000 for direct OpenAPI/API access. Raw data is a host bind mount, not image content.
- `db`: PostgreSQL 16 with a persistent named volume and readiness check.
- `migrate`: explicit one-shot Alembic upgrade service under the `tools` profile. API startup does not wait for PostgreSQL or migrations, preserving file-backed degraded mode.

Start the stack and apply migrations:

```powershell
docker compose up --build -d
docker compose ps
docker compose --profile tools run --rm migrate
```

The API and web containers use restart policies. The API healthcheck is process liveness and does not report PostgreSQL as healthy. PostgreSQL has its own container healthcheck. The `migrate` command advances the existing schema. It does not reset, delete, recreate, or overwrite the database.

Open:

- Dashboard: `http://localhost:5173`
- OpenAPI: `http://localhost:8000/docs`
- API process liveness: `http://localhost:8000/api/v1/health/live`
- Database readiness: `http://localhost:8000/api/v1/health`

Compose binds published ports to loopback by default. Change the port binding deliberately if remote access is required, and put the dashboard behind an authenticated TLS reverse proxy before exposing it to a network. The current application has no user authentication layer.

Stop while preserving PostgreSQL data:

```powershell
docker compose down
```

Restart with `docker compose up -d`. `docker compose down -v` deletes the database volume and is destructive; use it only when the contents are intentionally disposable.

## 6. Local development

### Backend

From the repository root:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://thermoguard:<URL-safe-password>@localhost:5432/thermoguard"
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

If `DATABASE_URL` is not set, the API starts without a database engine and PostgreSQL health returns degraded/unavailable; file-backed API routes remain usable. Set `DATABASE_URL` before starting when PostgreSQL is available. Apply migrations explicitly after PostgreSQL is available:

```powershell
& .\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

### Frontend

In a second terminal:

```powershell
Set-Location frontend
npm ci
$env:VITE_API_BASE_URL = "http://localhost:8000/api/v1"
npm run dev
```

The existing React design is unchanged by these deployment settings.

## 7. Health and operational checks

| Concern | Check | Interpretation |
|---|---|---|
| Frontend availability | `http://localhost:5173/` or Compose `web` health | Static SPA is being served; API data can still be unavailable separately |
| Backend process | `GET /api/v1/health/live` | HTTP 200 means API process can answer requests; it makes no database claim |
| Database | `GET /api/v1/health` | HTTP 200 means PostgreSQL answered `SELECT 1`; HTTP 503 means degraded/unavailable |
| Dataset availability/provenance | `GET /api/v1/data-integration/datasets`, `/api/v1/data-quality` | File presence, audit hashes, field mapping status and provenance |
| Model artifact availability | `GET /api/v1/models/status`; source-specific inference routes | Readiness and exact model state; missing sources/artifacts return unavailable errors |
| Performance visibility | `GET /api/v1/performance/runtime` | Worker-local cache counters are available; API latency and process memory remain `UNAVAILABLE` |
| Configuration | Startup logs and `/api/v1/health` status | Invalid DSN, timeout, or log-level configuration fails application startup |

Health checks are intentionally split: dataset and model details are not loaded or hashed on every liveness probe. No health route reports industrial plant connectivity; there is no plant connection.

## 8. Migrations, shutdown, and recovery

For a new database, wait for the `db` healthcheck, then run the `migrate` profile command before relying on the persistence schema. Repeat the migration command after a new backend release; Alembic applies only pending revisions. Back up the named `postgres_data` volume before any operational schema/data maintenance. No migration downgrade or volume deletion is part of normal startup.

When PostgreSQL is stopped after startup, API process liveness remains 200, database readiness returns 503 after the configured connection timeout, and file-backed report/dataset/model routes continue to work. Once PostgreSQL is available again, database readiness recovers on the next request through SQLAlchemy pool pre-ping/new connection behavior. This recovery behavior still requires verification against a live Docker/PostgreSQL runtime; see the Phase 17 report.

## 9. Test and build commands

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
Set-Location frontend
npm ci
npm test
npm run build
Set-Location ..
docker compose config
```

The Phase 17 report records which commands passed in this environment. If the managed environment blocks TCP or Docker Engine access, TestClient/Chrome/Docker runtime checks remain unverified; do not infer their success from direct route tests or static configuration checks.

## 10. Troubleshooting

- **Compose says `POSTGRES_PASSWORD` is missing:** set a non-empty value in root `.env`; do not modify the Compose requirement or commit the secret.
- **Dashboard loads but report data fails:** check `/api/v1/health/live`, then inspect browser network requests and API logs. For database failures also check `/api/v1/health` and `docker compose logs db api`.
- **Database is degraded:** inspect `docker compose ps`, `docker compose logs db`, and `DATABASE_URL`; wait for `pg_isready`. The short connection timeout is deliberate. File-backed APIs remain independent.
- **Migrations fail:** run `docker compose --profile tools run --rm migrate` and inspect its error. Do not delete the volume to make a migration pass.
- **Dataset-backed endpoints return unavailable:** verify the expected files and checksums against the inventory and place them under the documented `data/raw/` paths. Compose exposes this directory read-only.
- **Model inference returns unavailable/integrity error:** verify the model/source file presence and provenance. Do not retrain or replace artifacts merely to clear an error.
- **Browser cannot reach Docker API:** the development Docker Desktop Linux engine may not be running. `docker compose config` can validate YAML/interpolation, but it does not validate container builds or startup.
- **Local frontend uses the wrong API:** set `VITE_API_BASE_URL` before `npm run dev`; in Compose the build uses same-origin `/api/v1` and Nginx proxies it internally.

## 11. Deployment boundaries

This is a read-only analytics/demo service with no authentication or equipment-control routes. It has not been certified for production, operational safety, cybersecurity, high availability, load, or real industrial use. Synthetic Twin scenarios and public measured datasets are explicitly distinguished; they are not verified measurements from the user's facility.
