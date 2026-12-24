# Phase 5 — SteamGuard AI

## Run and outputs

From the project root:

```powershell
.\.venv\Scripts\python.exe -m backend.app.modules.steamguard.pipeline
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The read-only analysis consumes only the two Phase 4 `scidata_boiler` outputs and keeps the completed and uncompleted variants separate. Outputs are under `data/processed/steamguard/`: per-variant anomaly and sensor-fault JSONL reports, detection summaries, `evaluation_report.json`, `feature_model_metadata.json`, `fault_classification_report.json`, `mass_balance_assessment.json`, and `provenance.json`.

## Detector methods

- **Process anomaly candidates:** each sensor reading is compared with the mean and population standard deviation of up to 60 strictly earlier samples; at least 30 historical readings are required. A score of at least 6 standard deviations opens an event episode. Scores are uncalibrated screening statistics, not fault probabilities. Zero-variance transitions are marked with a null score.
- **Missing / nonfinite sensor readings:** direct quality events. Phase 4 already converted nonfinite values to blanks and retained only a row-level count. The actual dataset has no nonfinite readings; if an unattributed invalid count occurs, SteamGuard does not guess which sensor was affected.
- **Stuck sensor candidate:** exactly 12 equal readings following a 12-sample window that varied. This is a candidate because a truly steady process can also be constant.
- **Sudden change candidate:** a step change compared with up to 60 preceding step changes and a 6-standard-deviation threshold. Event cooldown limits repeated notifications. Without variable units or operating envelopes, abrupt process transitions may trigger this candidate.
- **Gradual drift candidate:** a 12-sample monotonic window shifted by at least three baseline robust scales relative to the immediately preceding 12 samples. It is a candidate only; process ramps can look like sensor drift.
- **Timestamp irregularity:** adjacent intervals are compared with the source-audited 5-second cadence. Source values remain naive because the publication declares no timezone.

All detector inputs are past-only at each timestamp. They do not read later rows to score or confirm earlier events. Sensor-quality/fault candidates are reported separately from process-anomaly candidates. Thresholds are heuristic and are not engineering alarms.

## Isolation Forest and evaluation

The runner checks for NumPy and scikit-learn. Neither imports in the project's `.venv`, so Isolation Forest is recorded as skipped. If both are installed later, the optional path fits an unsupervised Isolation Forest on that variant's chronological training segment and scores only its held-out segment with a fixed random seed; it does not use labels.

No verified fault-event labels exist for the local measured data. The evaluation report therefore leaves precision, recall, F1, and ROC AUC null. It reports only event counts, holdout coverage and score summaries. These descriptive counts must not be presented as accuracy or validated field performance. Fault classification remains gated until a documented label source and provenance-matched model are registered.

## Steam-loss mass balance

`mass_balance.py` implements a control-volume residual interface. A valid estimate requires a verified inlet steam mass-flow measurement, all outlet/use flows across the same declared boundary, verified kg/s units and mappings, aligned timestamps, and documented boundary completeness plus steady-state or inventory-change handling. A calculated residual would still be an unaccounted mass-balance term, not proof of a leak.

The available boiler files have no verified tag-to-flow mappings or units and do not document a complete common boundary. SteamGuard therefore reports `INSUFFICIENT_DATA` and produces no loss estimate. Zenodo is excluded because it has no row timestamps and no numbered-column mapping/units. No real steam leak or steam-trap failure is claimed.

## Provenance and limitations

Each report retains source dataset, source filename, variant, source row and detection timestamp where available. Both inputs are `REAL_MEASURED`; completed and uncompleted data are never combined. The completed file contains source-provided imputation; the uncompleted variant retains its 30 missing values. Tag meanings and units remain unresolved. The detector's scores and candidate rules require operational review and validation against independently labeled events before deployment.
