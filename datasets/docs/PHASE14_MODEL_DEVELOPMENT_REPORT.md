# Phase 14 — Real-Data Model Development and Evaluation

**Status: completed with explicit gates.** Two source-specific real-data forecasting models and two separately labeled LBNL simulated fault experiments were trained. Scientific Data ML anomaly detection and steam-trap fault classification were not trained because required source mappings or labels are unavailable. No model predicts plant thermal/steam demand.

## Readiness decisions

| Experiment | Readiness/result | Target and provenance | Model/inference |
|---|---|---|---|
| A — OpenML boiler output | `TRAINED` | `steam_output_flow`; source-described boiler SteamOutput flow, source unit notation `ton/h (source notation; ton basis unspecified)`; `REAL_MEASURED` | Random Forest, one sample (one minute) ahead. API inference available. This is boiler output, not plant demand. |
| B — Scientific Data boiler anomaly | `INSUFFICIENT_DATA` for Phase 14 ML | Real measured rows, but exact publication tag-to-local CSV header alignment is unverified. Completed and uncompleted variants remain distinct. | No Isolation Forest trained on unidentified channels. Existing Phase 5 generic statistical candidates remain, without verified fault accuracy. |
| C — UCI electrical consumption | `TRAINED` | `Usage_kWh`, documented industrial electricity consumption in kWh; `REAL_MEASURED` | Random Forest, one sample (15 minutes) ahead. API inference available. This is electrical energy, not thermal demand. |
| D — LBNL boiler faults | `TRAINED_SIMULATED_BENCHMARK` | File-level labels distinguish source-documented fault-free and simulated fault scenarios. Six inventory-documented points; pump-power points excluded because they are absent in eight cases. | Isolation Forest trained on normal-only data, plus supervised Random Forest using simulated file labels and held-out whole scenario files. Only the supervised model is exposed for inference; results are not real-plant validation. |
| E — Steam-trap fault classification | `INSUFFICIENT_DATA` | No trap-identified measurements, trap identifiers or verified fault labels. | No model trained; no inference available. |

The pipeline checks source checksums, finite/nonmissing target readings, duplicate timestamps, exact observed cadence, source unit/meaning evidence, provenance, feature readiness and minimum sample count. It does not impute data or merge datasets. The OpenML target’s ton basis remains unresolved; evaluation is in the unchanged source numeric scale and no conversion is performed.

## Real-data forecasting methods and metrics

Both models are Random Forest regressors (`n_estimators=200`, `max_depth=14`, `min_samples_leaf=2`, `random_state=14`, one worker). Features use only the preceding target history: lags 1, 2, 3, 6 and 12; trailing means over 3 and 12 samples; trailing 12-sample standard deviation; and one-/three-sample changes. The target sample and future rows are excluded from features. Splits are chronological 70% train, 15% validation and 15% test. Training uses the train segment; the held-out test set is reported separately. Baselines use persistence and the 12-sample rolling mean. One-step horizons follow each source’s verified sample interval; these do not correspond to Phase 7’s 15/30/60-minute plant-demand horizons.

### A. OpenML boiler steam-output flow

44,643 rows at 60-second cadence; no missing target values or duplicate timestamps. Test segment: 6,697 targets, 2013-02-04 03:24 through 2013-02-08 19:00 (naive source timestamps; timezone unknown). Metrics are in the source unit notation listed above.

| Test model | MAE | RMSE | R² |
|---|---:|---:|---:|
| Random Forest | 0.6241 | 0.9005 | 0.9429 |
| Persistence | 0.6438 | 0.9220 | 0.9402 |
| 12-sample rolling mean | 0.7818 | 1.2000 | 0.8986 |

These are one-minute source-series metrics. They do not establish a plant-demand forecast or mass-balance accuracy.

### C. UCI electricity consumption

35,040 rows at 900-second cadence; no missing target values or duplicate timestamps. Test segment: 5,256 targets, 2018-11-07 06:00 through 2018-12-31 23:45 (naive source timestamps; timezone unknown). Metrics are kWh per source interval.

| Test model | MAE (kWh) | RMSE (kWh) | R² |
|---|---:|---:|---:|
| Random Forest | 4.5913 | 9.8471 | 0.9002 |
| Persistence | 5.0558 | 11.6503 | 0.8603 |
| 12-sample rolling mean | 11.9255 | 22.0797 | 0.4982 |

This predicts the next electrical-consumption record only. No energy-to-power conversion or thermal interpretation is applied.

## D. LBNL simulated benchmark

The pipeline verifies SHA-256 for all 17 extracted CSVs. It samples one row per 60-minute interval and uses six source-inventory-documented points. No pump-power feature is used because eight scenario files document those points as absent.

The normal-only Isolation Forest uses the first 70% of the normal scenario for fitting and the next 15% to set a 1st-percentile threshold. On 141,458 held-out samples (normal final 15% plus all 16 fault files), precision was 0.9918, recall 0.2172, F1 0.3563 and ROC AUC 0.4095. The low AUC and low recall show unsuitable discrimination; this model is not exposed as an operational fault candidate.

The supervised Random Forest uses source-file scenario labels: normal file versus documented fault scenario files. Whole fault files are separated: 11 scenario files for training, three for validation and two for test (`BoilerPlant_boiler_foul_095.csv`, `BoilerPlant_boiler_PI.csv`). Normal data is divided chronologically 70/15/15. The test set contained 18,832 sampled points (1,314 normal, 17,518 fault-scenario points): precision 0.9869, recall 0.7009, F1 0.8197 and ROC AUC 0.8442. Confusion counts: TN 1,151; FP 163; FN 5,240; TP 12,278.

This benchmark is simulated EnergyPlus–Modelica building hot-water equipment, not industrial steam. The two held-out fault files are a limited test sample; results do not imply generalization across all faults, equipment, sites or real measured systems.

## Artifacts and inference

All Phase 14 outputs are under `data/processed/phase14/`:

- `model_readiness_and_results.json` — compact experiment statuses/metrics and model capability summary.
- `model_capability_matrix.json` — model availability and scope boundaries.
- `openml_steam_output_flow_1step/` and `uci_electricity_usage_1step/` — `model.joblib`, `metadata.json`, `evaluation.json` and chronological test predictions.
- `lbnl_simulated_fault_detection/` — Isolation Forest artifact and its negative benchmark evaluation.
- `lbnl_simulated_fault_classifier/` — supervised simulated benchmark model, evaluation and metadata.

FastAPI exposes `GET /api/v1/models/status`, `GET /api/v1/models/forecast/{model_id}/next`, and `POST /api/v1/models/anomaly/lbnl-boiler`. Forecast inference verifies the serialized model hash, re-reads checksum-verified historical source rows, requires 12 finite cadence-contiguous observations, and returns the next source timestamp, unchanged source unit, model version and provenance. It is a projection after the final stored record, not a live feed. LBNL inference requires exactly six finite documented point values and returns `SIMULATED_BENCHMARK` provenance.

## Capability matrix

| Model capability | Status | Operational boundary |
|---|---|---|
| OpenML boiler steam-output one-step model | Model and API inference available | Source boiler-output series only; no plant-demand claim. |
| UCI electricity one-step model | Model and API inference available | Electricity consumption only. |
| Scientific Data Isolation Forest | `INSUFFICIENT_DATA`; not trained | Local tag-to-header alignment remains unresolved. |
| LBNL Isolation Forest | Trained, evaluated unsuitable; not operational | Poor held-out simulated discrimination (ROC AUC 0.4095). |
| LBNL supervised fault scenario classifier | Model and API inference available for benchmark use | Simulated-only, with limited held-out fault-file coverage. |
| Steam-trap fault classifier | `INSUFFICIENT_DATA`; not trained | Missing trap-specific data and verified labels. |
| Thermal/steam demand forecast | `INSUFFICIENT_VERIFIED_TARGET` | Neither source-specific model is a plant-demand model. |

XGBoost is not installed/available and was not evaluated. scikit-learn was missing from `.venv` despite already being pinned in root `requirements.txt`; the pinned `scikit-learn==1.9.0` was installed into the project `.venv`, and `pip check` passed. Backend requirements now list the runtime dependencies required by the model module.

## Validation

Automated tests cover readiness failures, cadence/missing-value gates, chronological splitting, no-future feature construction, deterministic estimator behavior, source-based inference, unknown model rejection, malformed simulated inputs and provenance. Final validation: **78 backend tests passed**, **3 frontend tests passed**, and the TypeScript/Vite production build passed. The project `.venv` reports `pip check` clean. Phase 10's 124 protected checksum entries all matched after restoring the two known Phase 7 test-generated forecasting JSON outputs from the preserved Phase 12 snapshot. Raw checksums, including OpenML and UCI model inputs, remain unchanged. The frontend initial JS output is 264.92 kB and the deferred chart chunk is 449.23 kB; no CSS/style file was changed.

Raw files and Phase 4–13 artifacts are not modified by training. No dashboard CSS, colors, layout, spacing, typography, navigation or component placement is changed. The existing forecast page continues to show that plant thermal demand is unavailable; it reports the separately named one-step models and test metrics without relabeling their targets.
