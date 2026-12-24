# Model and algorithm report

## Implemented algorithms

- **Phase 4 preprocessing:** preserves rows and original fields, records provenance/row numbers, flags exact duplicates, missing/nonfinite cells, reports Tukey IQR counts without clipping/deletion, and only creates causal features when a verified timestamp/cadence is supplied. The audited production boiler/Zenodo data do not receive invented physical meanings.
- **SteamGuard:** rolling past-only statistical screening and sensor data quality/fault candidates (missing, nonfinite, stuck, sudden change/drift and timestamp irregularity as supported). These are uncalibrated heuristics and cannot establish a leak, trap failure, or confirmed instrument fault.
- **ThermoSync:** unit-validated heat balance and temperature/approach/schedule compatibility checks. Real assessment is gated when required measured variables are missing. Synthetic twin scenarios remain clearly separate.
- **Forecasting:** persistence/rolling/seasonal-naive helpers and chronological causal evaluation utilities exist. Production suitability is `INSUFFICIENT_VERIFIED_TARGET`; no forecasts or accuracy metrics are emitted. No ML model has been fitted.
- **Optimisation:** deterministic standard-library min-cost-flow allocation under source/edge/load/external capacity, temperature compatibility and schedule constraints. Current pipeline operates on digital-twin synthetic source/load inputs. Incomplete inputs result in a gated status; infeasible demand has explicit solver status/explanation.
- **Copilot:** deterministic document/report retrieval and answer templates. Numerical what-if calculations invoke the actual optimizer in memory, with synthetic labels. It is not an LLM, classifier, or controller.

## Phase 10 metrics policy

Constraint and balance checks, statuses, provenance, reproducibility and runtime are reported only where the implementation yields measurable values. Precision, recall, F1, forecasting accuracy, real steam loss and industrial savings are omitted because no verified labels/targets/measurements support them. Phase 10 synthetic scenario detections demonstrate code paths only and are not model performance estimates.

## Phase 14 model evaluation

Phase 14 adds source-specific one-step Random Forest forecasting for OpenML boiler steam-output flow (source unit notation retained) and UCI electrical `Usage_kWh` (kWh). Models use only 12 prior values and chronological 70/15/15 partitions; they do not forecast plant thermal demand. LBNL's documented simulated scenario labels support a held-out-file simulated fault classifier, while its Isolation Forest had poor discrimination and is not operational. Scientific Data ML anomaly training remains blocked because source tags are not exactly aligned to CSV headers. See [the Phase 14 report](datasets/docs/PHASE14_MODEL_DEVELOPMENT_REPORT.md) for exact metrics, model artifacts and limitations.
