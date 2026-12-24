# Database Setup

The backend uses PostgreSQL 16 and SQLAlchemy with the psycopg 3 driver. SQLite is not a supported substitute. The API uses bounded database connection and pool timeouts (three seconds by default). `GET /api/v1/health/live` reports API-process liveness independently of PostgreSQL; `GET /api/v1/health` checks PostgreSQL and returns HTTP 503 with `status=degraded` when it cannot be reached. File-backed reports, datasets, and models remain available while the API process is running and the database is unavailable.

## Docker Compose setup

1. Start Docker Desktop and wait until its Linux engine is ready.
2. Create a private root `.env` based on `.env.example` and set a unique URL-safe `POSTGRES_PASSWORD`. Compose refuses a blank password. Do not commit `.env`.
3. Start PostgreSQL and the API/dashboard. The API starts independently of database readiness so file-backed routes remain usable in degraded mode:

```powershell
docker compose up --build -d
docker compose ps
```

Compose health-checks PostgreSQL and the API process. Run the explicit, repeatable Alembic upgrade when the database is healthy:

```powershell
docker compose --profile tools run --rm migrate
```

The migration command only advances the existing schema; it does not drop the database or volume. Compose stores PostgreSQL data in the persistent `postgres_data` volume.

For a backend started directly on Windows, set `DATABASE_URL` to the same database and password, using host `localhost`:

```powershell
$env:DATABASE_URL = "postgresql+psycopg://thermoguard:<URL-encoded-password>@localhost:5432/thermoguard"
```

Replace the placeholder locally; do not paste credentials into source, documentation, shell transcripts, or support reports. URL-encode reserved characters in the password. The `.env` file is loaded from the process working directory. The default development DSN only works with the matching local development credentials.

## Verify

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

Expected database-connected response is `{"status":"ok","database":"ok", ...}`. An unavailable database yields HTTP 503 and `{"status":"degraded","database":"unavailable"}`. The API liveness probe remains HTTP 200 in that case. Migration status can be checked with:

```powershell
& .\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini current
```

The stabilization environment had no PostgreSQL listener and no reachable Docker engine, so live migration and database verification remain pending.

To stop the stack while preserving the database volume, run `docker compose down`. `docker compose down -v` deletes the local PostgreSQL data volume and should only be used when that data is intentionally disposable.
