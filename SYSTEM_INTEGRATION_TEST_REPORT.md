# System Integration Test Report

**Status: application integration is partially verified; environment-level acceptance is blocked by PostgreSQL and Docker availability.** This report records observed checks and does not claim production readiness.

## Results

| Check | Result | Evidence / limitation |
|---|---|---|
| Backend and module tests | PASS: 54/54 | `.venv\Scripts\python.exe -m unittest discover -s tests -v`; covers API contracts, modules, insufficient data, preprocessing, synthetic scenarios and stability configuration. |
| Frontend tests | PASS: 3/3 | `npm test` in `frontend`, as recorded in the baseline audit. |
| Frontend production build | PASS | `npm run build` in `frontend`, as recorded in the baseline audit; restored dashboard source was left unchanged. |
| API local startup | PASS, with DB limitation | Uvicorn started using the documented `.venv` command. Frontend root returned HTTP 200; 15 sampled read/report endpoints returned HTTP 200. |
| CORS | PASS for local dev origin | Preflight from `http://localhost:5173` returned the matching allowed origin. |
| Database health | BLOCKED | `/api/v1/health` returned HTTP 503 with database unavailable; no listener on TCP 5432. |
| PostgreSQL migrations | NOT RUN | No database connection available. |
| Docker Compose syntax | PASS | `docker compose config` parsed in the Phase 10 validation record. |
| Docker runtime/build | BLOCKED | Docker CLI cannot connect to Docker Desktop Linux engine pipe. No container startup/build pass is claimed. |
| Browser console/responsive inspection | NOT VERIFIED | Browser automation runtime was unavailable; server response and production build are not a substitute for visual inspection. |
| Real demand forecast | Correctly unavailable | Forecast endpoint reports `INSUFFICIENT_VERIFIED_TARGET`; no forecast metrics are claimed. |
| Measured waste-heat recovery | Correctly unavailable | Current source/load inputs do not support measured industrial recovery; digital-twin scenarios remain synthetic. |

## Reproduction

From the repository root:

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests -v
Set-Location frontend
npm test
npm run build
```

The direct API endpoint sampling is documented in [PROJECT_STABILITY_AUDIT.md](PROJECT_STABILITY_AUDIT.md). Full-stack runtime verification requires PostgreSQL and a running Docker engine.
