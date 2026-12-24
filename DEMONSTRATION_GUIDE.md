# ThermoGuard AI demonstration guide

## Start

Backend terminal from repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Frontend terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. For the full container stack use `docker compose up --build` and open the same dashboard URL.

## Repeatable scripted scenarios

From repository root run:

```powershell
.\.venv\Scripts\python.exe datasets\scripts\phase10_validate.py
```

The script reads raw data and Phase 3–9 artifacts without regenerating them, runs the existing detectors/optimizer on fixed synthetic fixtures, validates API responses, benchmarks preprocessing in memory and writes only:

- `data/processed/phase10/demonstration_scenarios.json`
- `data/processed/phase10/validation_summary.json`

All generated demo scenarios are labeled `DIGITAL_TWIN_SYNTHETIC`. The normal signal, abnormal generic signal, missing/nonfinite sensor sample, recovery-enabled, unavailable-source, reduced-effectiveness, increased-demand and insufficient-input cases are deterministic. The combined workflow shows SteamGuard candidate counts, ThermoSync measured-data gate, forecast gate and synthetic optimizer status.

## Dashboard walk-through

1. **System overview:** scenario KPIs and no-live-connection notice.
2. **SteamGuard:** switch completed/uncompleted variants; inspect candidate evidence and synthetic-only limitation.
3. **ThermoSync:** view scenario inventory, compatibility and recovery gate.
4. **Forecasting:** select 15/30/60-minute horizon; confirm `INSUFFICIENT_VERIFIED_TARGET` and no fabricated values.
5. **Optimisation:** compare baseline, recovery, unavailable source, reduced efficiency and demand sensitivity; inspect allocations and constraints.
6. **Copilot:** ask about report-backed facts; optionally enable what-if to calculate a synthetic scenario. Review its sources and provenance.
7. **Data quality:** inspect archive provenance, unresolved mappings, missing values and static artifact freshness.

Synthetic case changes are demonstrations, not facility savings. SteamGuard flags remain candidates; no fault or steam leak is confirmed.
