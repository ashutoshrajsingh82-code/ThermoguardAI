# Application Startup Guide

## Full stack with Docker Compose

Prerequisites: Docker Desktop with Compose running. From the repository root:

```powershell
Copy-Item .env.example .env
# Edit .env and set a unique URL-safe POSTGRES_PASSWORD; Compose rejects an empty value.
docker compose up --build
docker compose --profile tools run --rm migrate
```

Open the existing dashboard at `http://localhost:5173`, API documentation at `http://localhost:8000/docs`, API liveness at `http://localhost:8000/api/v1/health/live`, and database readiness at `http://localhost:8000/api/v1/health`. A database HTTP 503 means the database is unavailable; file-backed dashboard and model routes can still work in degraded mode.

Stop without deleting the database volume using `Ctrl+C`, then `docker compose down`.

## Local API and Vite development server

Start PostgreSQL and apply migrations as described in [DATABASE_SETUP.md](DATABASE_SETUP.md). The API uses bounded connection and pool waits. Open two PowerShell terminals at the repository root.

Terminal 1:

```powershell
& .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

Terminal 2:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. The frontend defaults to `http://localhost:8000/api/v1`; set `VITE_API_BASE_URL` only if the API is hosted elsewhere. `--app-dir backend` is required for the root-based Uvicorn command because the Python package is under `backend/app`.

## Verification commands

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
Set-Location frontend
npm test
npm run build
```

See [SYSTEM_INTEGRATION_TEST_REPORT.md](SYSTEM_INTEGRATION_TEST_REPORT.md) for what was verified and what remains blocked.
