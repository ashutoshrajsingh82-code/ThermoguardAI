# Remaining Issues and Verification Blockers

## Environment blockers

1. **PostgreSQL is unavailable in the audited environment.** The API health route returned 503 and migrations could not be exercised. Start PostgreSQL or Docker Desktop, configure a private `DATABASE_URL`, then verify Alembic and `/api/v1/health` before calling the complete stack operational.
2. **Docker daemon is unavailable.** The Docker CLI is present, but it cannot connect to the Docker Desktop Linux engine pipe. Compose configuration parses, but image builds and container startup remain unverified.
3. **Browser-level validation is incomplete.** Frontend tests, build, and HTTP serving passed; the configured browser inspection tool failed to initialize, so console, navigation interactions, and responsive layouts require a manual/browser-enabled check.
4. **Git has no committed baseline.** The current branch is unborn and the project files appear untracked. Use the project’s normal reviewed backup/initial-commit workflow before broad future changes; no reset or broad restore was run here.

## Data and deployment limitations

- Dataset audit limitations remain as documented in the Phase 3–10 reports. The Zenodo numbered columns do not have verified variable mappings or units.
- No verified plant steam/thermal demand target is available. Forecasting correctly reports `INSUFFICIENT_VERIFIED_TARGET`.
- ThermoSync and joint optimization use synthetic digital-twin scenarios where verified industrial measurements are unavailable; they do not establish actual savings or steam-loss detection.
- No real-time equipment connection or control path is configured.
- Frontend dependencies declared as `latest` remain lockfile-resolved rather than explicitly range-pinned. `npm ci` preserves current reproducibility, but an intentional dependency upgrade should pin reviewed versions.
- Compose does not define API readiness health checks; only its database readiness is checked. Runtime impact remains unverified because Docker could not be started.

## Exit criteria

Project stabilization remains **incomplete** until a live PostgreSQL connection and migrations are verified, Docker build/startup is run successfully (if Compose is the deployment target), and browser-level dashboard checks are completed. Passing unit/API contract tests do not remove these blockers.
