# ThermoGuard AI system architecture

## Implemented structure

- `datasets/registry`, `datasets/audits`, `datasets/mappings`, and `datasets/raw`: acquisition records, audits, source metadata and variable-mapping evidence.
- `data/raw`: preserved source archives/workbooks. `data/processed/scidata_boiler` and `zenodo_ies`: Phase 4 read-only transforms, with provenance and validation reports.
- `backend/app/modules/steamguard`: generic past-only anomaly and sensor-quality candidate detectors plus gated mass balance.
- `backend/app/modules/thermosync`: unit-checked source/load model, compatibility and synthetic examples.
- `backend/app/modules/forecasting`: target suitability gate and reusable causal forecast helpers. No target is currently eligible.
- `backend/app/modules/model_development`: readiness-checked Phase 14 training/evaluation for source-specific forecasts and a separate LBNL simulated benchmark; saved artifacts are isolated under `data/processed/phase14/`.
- `backend/app/modules/optimisation`: deterministic min-cost-flow allocation solver and synthetic scenario pipeline.
- `backend/app/modules/digital_twin`: deterministic simulator isolated from industrial equipment.
- `backend/app/api/phase9.py`: report-backed API, schemas, Copilot endpoint and synthetic what-if execution.
- `backend/app/api/model_development.py`: read-only trained-model status, historical one-step source forecasts, and labeled LBNL simulated benchmark inference.
- `backend/app/modules/copilot`: local retrieval from reports/docs plus templated answers; no generative model.
- `frontend`: React/TypeScript dashboard. Recharts charts are loaded lazily from `src/charts.tsx`.
- PostgreSQL/SQLAlchemy/Alembic are present for application persistence contracts. Current report APIs read checked-in local artifacts and do not depend on the database.

## Data flow

```text
data/raw + acquisition provenance
  -> Phase 3 audits and mapping registry
  -> Phase 4 provenance-preserving preprocessing
      -> Phase 5 SteamGuard candidate reports
      -> Phase 6 ThermoSync (real-data gate; synthetic twin scenarios)
      -> Phase 7 forecasting suitability (target gate)
      -> Phase 8 constraint optimizer (synthetic twin cases)
  -> Phase 9 FastAPI artifact endpoints -> dashboard / retrieval Copilot
  -> Phase 10 read-only end-to-end validation + labeled demo artifacts
```

Phase 13 adds a separate `backend/app/modules/data_integration` read-only catalogue and source-series layer. `datasets/mappings/canonical_real_fields.json` is the explicit allowlist, and the implementation rechecks the selected raw file SHA-256 before reading. Timestamp parsing/order changes and source unit notation are returned with source row numbers, transformation history, quality counts and provenance. The capability matrix is served as evidence, not as a model-performance claim. The Data Quality page consumes the catalog/matrix through the existing endpoint without changing CSS or layout.

SteamGuard candidate counts are advisory and are not mapped to source availability. ThermoSync has no verified real source/load pair; forecasting has no verified demand target; optimizer scenarios use synthetic twin inputs. The dashboard does not implement a real-time industrial connection or equipment write/control path.

## Runtime

Run backend from repository root: `.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload`. Run frontend in a second terminal: `cd frontend; npm ci; npm run dev`. Compose uses a production Vite build served by Nginx, a FastAPI service, and PostgreSQL. Raw datasets are mounted read-only at `/app/data/raw` rather than copied into the API image. See [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md), [API_DOCUMENTATION.md](API_DOCUMENTATION.md), and [README.md](README.md).
