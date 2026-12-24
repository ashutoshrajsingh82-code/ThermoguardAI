# ML Architecture Upgrade Audit and Implementation Status

**Status: PARTIALLY IMPLEMENTED.** The registry endpoint, frontend inventory and leakage-safe sequence utilities are implemented and tested. XGBoost and LSTM models have not been trained or enabled because dependencies/data prerequisites are missing.

## Audit result

The project already has a reproducible Phase 14 scikit-learn pipeline. Random Forest regressors are trained for source-specific one-step OpenML steam-output flow and UCI electricity consumption. The LBNL EnergyPlus–Modelica simulated boiler benchmark has a Random Forest scenario classifier and a held-out grouped-file evaluation. An Isolation Forest benchmark result is recorded as unsuitable and is not an operational candidate. SteamGuard's measured-data statistical anomaly and sensor-quality detectors remain heuristic candidates, not supervised fault labels.

No local record has a verified plant thermal-demand target. OpenML steam output is not plant demand; UCI is electrical consumption; Scientific Data sensor tags still lack verified local semantic and unit mappings. Therefore no plant-demand, plant heat-recovery or real fault classifier can be trained from the current data without changing the evidence boundary.

## Dataset-to-model decisions

| Dataset / records | Provenance and label status | Model decision |
|---|---|---|
| OpenML 41170 boiler CSV | `REAL_MEASURED` historical public dataset; source-described SteamOutput flow; source time has 60-second cadence; source unit `ton/h` basis unresolved | Existing Random Forest one-step source-series model remains. A future LSTM may forecast only this named source series at 15/30/60-minute offsets after dependency and sequence pipeline validation. It cannot be called plant demand. |
| UCI Steel | `REAL_MEASURED`; `Usage_kWh` documented; 900-second cadence | Existing Random Forest one-step electricity model remains. A future LSTM may predict electricity only; it cannot be called thermal demand. |
| LBNL simulated boiler plant | `SIMULATED_BENCHMARK`; file-level documented injected scenarios; existing grouped-file Random Forest classifier has two held-out fault files | Candidate XGBoost comparison may use the same feature set and exact file-level split, explicitly benchmark-only. XGBoost is unavailable, so it was not trained. Existing results are not relabelled as real faults. |
| CFB Boiler Synthetic Fault Dataset candidate | Hosted card describes 600 measured-origin normal rows plus 720 synthetic injected-fault rows at 5 seconds; hosted viewer reports 86,400 rows, a material discrepancy. No validated local archive/schema/checksum/label ordering is available. | Do not train. Stage and audit the downloaded source and resolve row count, label boundary, source provenance, class balance, license and chronological/equipment split before any XGBoost/RF experiment. |
| Scientific Data 2025 boiler | `REAL_MEASURED`; 5-second cadence, but local tag meaning/unit mapping unresolved and no verified fault labels | No supervised XGBoost or LSTM plant-demand use. Existing SteamGuard heuristic screen only; no trained classifier promotion. |
| Zenodo Industrial Park | `REAL_MEASURED` provenance at dataset level; numbered columns unmapped and no verified timestamps | No model field or target registered. |

## Central registry and API

`GET /api/v1/models/registry` is generated from active Phase 14 model metadata/evaluation artifacts and current dependency availability. The registry contains model/version, module/task, dataset/provenance, target/features, training date, split, metrics, artifact path/hash and boundaries for trained models. It also lists gated XGBoost, LSTM, CFB and plant-demand candidates with explicit readiness blockers. Candidate records are not trained models. The forecasting page displays this registry using existing table/panel styles.

Existing inference remains in `/api/v1/models/forecast/{model_id}/next` and `/api/v1/models/anomaly/lbnl-boiler`. No new classifier inference is enabled. The existing LBNL endpoint remains `SIMULATED_BENCHMARK` only.

## Sequence utilities implemented

`backend/app/modules/ml_architecture/sequences.py` provides verified-cadence horizon offsets, past-window/future-label construction, chronological split boundaries and train-only standardization. It rejects nonfinite targets, irregular timestamps, fractional cadence offsets and insufficient sequence length. For 60-second OpenML data offsets are 15/30/60 samples; for the 900-second UCI data they are 1/2/4. These utilities do not fit or serialize an LSTM.

## Dependency and training status

The project `.venv` currently has scikit-learn but does not import `xgboost` or `torch`. Root requirements pins Torch but the active environment does not have it installed; backend requirements do not include either package. No package installation was attempted. XGBoost and LSTM training are consequently blocked and there are no new metrics or artifacts. The sequence utilities and registry have unit tests, but no trained XGBoost/LSTM serialization or inference test can pass until a compatible dependency is installed and actual training data is validated.

Do not rerun Phase 14's `build()` for routine tests: it writes existing Phase 14 artifact directories. Existing Phase 14 model artifacts and model predictions were not regenerated during this upgrade. No raw dataset, processed dataset or trained model artifact was modified.

## Validation

- `.venv` import probe: `sklearn`, pandas and NumPy available; `xgboost`, PyTorch and TensorFlow unavailable.
- New focused sequence/registry tests validate registry gates, source-specific task boundaries, horizons, past-only windows, chronological split and train-only scaling.
- Plant thermal-demand readiness remains `INSUFFICIENT_VERIFIED_TARGET`.
- Existing Random Forest and simulated LBNL evaluation metrics remain as recorded in `PHASE14_MODEL_DEVELOPMENT_REPORT.md`; no new XGBoost/LSTM metrics are claimed.

## Next steps to complete training

1. Review the CFB candidate and source license; acquire the original file into dataset staging, run checksums/schema/timestamp/missingness audits and resolve the 1,320 versus 86,400 row discrepancy.
2. In an approved clean `.venv`, install a Python 3.13-compatible, pinned XGBoost release and PyTorch build after dependency lock and platform compatibility review. Do not silently alter system Python.
3. Implement XGBoost-versus-Random-Forest training on identical chronological/equipment or whole-scenario-file splits. Report class counts, confusion matrix, precision/recall/F1 and ROC-AUC where both classes are present; preserve simulated-fault provenance.
4. Implement an LSTM trainer for eligible source-specific series using the sequence utilities, train-only scaler fitting, same chronological splits and RF/persistence baseline comparisons for each horizon. Keep plant demand gated until a verified target is registered.
5. Run serialization, checksum, inference, API and browser validation before marking those candidates trained or available.

## Current commands

From the repository root, inspect dependency and artifact-backed readiness without retraining:

```powershell
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'backend'); from app.modules.ml_architecture.registry import build_registry; print(build_registry())"
```

Start the current API from `backend` and retrieve the registry:

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
Invoke-RestMethod http://localhost:8000/api/v1/models/registry
```

Current trained model inference routes are `GET /api/v1/models/forecast/openml_steam_output_flow_1step/next` and `GET /api/v1/models/forecast/uci_electricity_usage_1step/next`; the LBNL simulated benchmark endpoint is `POST /api/v1/models/anomaly/lbnl-boiler`. There is **no XGBoost or LSTM training command yet**. The existing Phase 14 `build()` writes the current artifact directories and was intentionally not invoked by this upgrade.

For the current dependency status and public CFB candidate notes, see the [Hugging Face dataset card](https://huggingface.co/datasets/josh23415612/cfb-boiler-synthetic-fault-dataset). The hosted row-count discrepancy must be resolved from acquired source bytes, not inferred from the preview.
