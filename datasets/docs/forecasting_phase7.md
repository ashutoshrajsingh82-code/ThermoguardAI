# Phase 7 — Thermal Demand Forecasting

## Run and outputs

Use the project virtual environment:

```powershell
.\.venv\Scripts\python.exe -m backend.app.modules.forecasting.pipeline
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Artifacts are under `data/processed/forecasting/`: `forecast_predictions.json`, `model_metadata.json`, `evaluation_report.json`, `baseline_comparisons.json`, `feature_importance.json`, `data_suitability_assessment.json`, and `provenance.json`. JSON output is deterministic. The pipeline reads audit and mapping metadata only; it does not read model input series or modify raw, Phase 4, Phase 5, or Phase 6 datasets.

## Target assessment

The pipeline returns `INSUFFICIENT_VERIFIED_TARGET` for 15, 30, and 60 minutes. No local variable is verified as thermal/steam demand with known units and an appropriate timeline:

- **2025 Scientific Data boiler:** source audit documents a 5-second cadence and 30 boiler tags, but `datasets/mappings/scidata_boiler.json` has no verified mappings. Boiler output, flow, pressure, temperature, or another operating tag is not assumed to equal plant demand.
- **Zenodo Industrial Park:** workbooks have numbered columns, no row-level timestamps, and no verified column meaning or units. They cannot support a time-horizon forecast.
- **OpenML boiler:** the dataset is absent locally. `SteamOutput` appears only in unverified mirror metadata and has not been audited for unit, semantics, or sampling interval.
- **Digital twin:** synthetic process demand values exist in scenario snapshots, but they do not form a documented regularly sampled history. They are not used to claim measured demand forecasting.

The Scientific Data completed and uncompleted files remain distinct. No target, forecast prediction, model fit, metric, or feature importance is fabricated. The production outputs contain empty prediction arrays and null per-horizon metrics with the blocking status and reason.

## Reusable forecasting utilities

`backend/app/modules/forecasting/engine.py` provides:

- 15/30/60-minute offset conversion when a verified interval divides the horizon exactly (for the documented 5-second boiler cadence: 180/360/720 samples).
- Chronological 70/15/15 train/validation/test index partitioning.
- Causal lag, rolling mean/std and per-sample rate features. Calendar features are deliberately not generated; timezone interpretation is unresolved.
- Persistence and trailing rolling-mean baselines, plus seasonal naive only when a seasonal period is explicitly supplied.
- Horizon-specific MAE, RMSE, MAPE for nonzero targets, and R-squared. Missing target/prediction pairs are skipped; MAPE and R-squared remain null when undefined.
- Held-out baseline evaluation that predicts test targets from earlier origins only and records each origin/target index to audit leakage.

The utilities are tested with labeled artificial test fixtures. Those fixtures are not data products or model evidence. The production pipeline does not invoke them until a verified target is registered. Random Forest and XGBoost are candidates; no plant model is currently fitted. In the current `.venv`, scikit-learn is installed and XGBoost is not; the plant-demand trainer uses Random Forest only after the target gate passes.

## Plant-specific multi-horizon model path

`backend/app/modules/forecasting/plant_demand.py` adds a separately gated training path. It accepts exactly one canonical field whose mapping contains:

```json
"forecast_target": {
  "role": "plant_thermal_demand",
  "verified": true,
  "approval_reference": "authoritative source or site mapping record"
}
```

The field must also have an explicit thermal/steam/heat demand meaning, documented unit and `unit_status` of `verified` or `source_documented`; the dataset must be `REAL_MEASURED`, have a checksum, and declare a timestamp column, parser format and positive sampling interval. A mapping alone does not pass if the canonical series adapter finds missing values, duplicate timestamps or irregular cadence. No imputation is performed.

Run the isolated trainer only after the target mapping is approved:

```powershell
.\.venv\Scripts\python.exe -m backend.app.modules.forecasting.plant_demand
```

The trainer derives offsets from the actual target cadence and requires an integer sample offset for each 15, 30 and 60-minute horizon. For each horizon it forms labels at `origin + offset`, partitions by chronological label timestamp (70% train, 15% validation, 15% test), and uses only 12 target observations through the origin as model features. It fits a seeded Random Forest on the training partition and compares persistence and trailing 12-sample mean baselines; seasonal naive is included only when a mapping declares a supported seasonal period. Reports include per-horizon offsets, split counts, baseline and model metrics, and held-out actual/prediction timestamps. Artifacts are isolated in `data/processed/forecasting/plant_thermal_demand/`.

`GET /api/v1/models/forecast/plant-thermal-demand/status` reports the mapping gate or the matching trained evaluation artifact. The Forecasting page displays this separately from the existing OpenML boiler steam-output and UCI electrical-consumption one-step experiences. Neither source-specific series can register as plant demand without a distinct, authoritative verified mapping for a true plant-demand target.

The current canonical mapping has **zero** `plant_thermal_demand` registrations. Thus no plant model was fitted and no plant metrics or predictions are available. The synthetic unit-test sequence exercises the algorithm only and is never written as plant output.

## Requirements to unblock measured forecasting

Register an authoritative demand tag and its unit, boundary/meaning, provenance, and cadence. Verify timestamp semantics and timezone if calendar features are wanted. Confirm target missingness and completed-file imputation treatment, choose a seasonality period from source-supported operating context, and then evaluate the three horizons with chronological holdouts and a simple baseline comparison before considering a model estimator.
