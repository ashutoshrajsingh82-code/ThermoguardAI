# ThermoGuard AI Dataset Inventory

Inventory last verified 2026-12-20. The seven requested dataset sources are all represented under `data/raw/`; availability does not imply suitability for a given model or plant. Raw/extracted paths are relative to the repository root.

| Dataset | Local files / state | Classification | Status | Main limitation |
|---|---|---|---|---|
| `boiler_2025` (Scientific Data / Xin’an) | Two ZIPs in `data/raw/boiler_2025/original/`; completed and uncompleted CSVs in separate `extracted/` folders. | `REAL_MEASURED` | `VERIFIED_WITH_LIMITATIONS` | No source timezone; units not verified; completed data uses source AutoReg imputation. |
| `hotmaps` | Industrial database, benchmarks, steam-generation efficiency and paper generic profiles. Chemicals profile absent. | `AGGREGATED_BENCHMARK` / modeled | `PARTIALLY_AVAILABLE` | Not telemetry. Chemicals profile missing. Generic paper profile is unitless. |
| `lbl_boiler` | ZIP, PDF inventory, 17 CSVs and TTL model. | `SIMULATED_BENCHMARK` | `VERIFIED_WITH_LIMITATIONS` | Simulated building hot-water plant, not industrial steam. Portal download terms apply. |
| `openml_boiler` | `41170-master.zip`, CSV, Parquet and JSON/README/license metadata. | `REAL_MEASURED` per source | `VERIFIED_WITH_LIMITATIONS` | `X` is `?` for every row; no target is flagged. CSV and Parquet have matching values after source-format normalization; raw representations remain distinct. Parsed timestamps sort to a regular one-minute series; timezone is unknown. |
| `slide` | Code repository, example input/output and example diagnosis scripts. | `SIMULATED_BENCHMARK` example | `PARTIALLY_AVAILABLE` | Actual benchmark training/evaluation data is not in this repository and no separate copy is present. |
| `uci_steel` | ZIP and extracted CSV; one redundant identical CSV copy retained. | `REAL_MEASURED` electrical | `VERIFIED_WITH_LIMITATIONS` | Electrical consumption, not steam/thermal demand; raw row order resets daily at midnight. |
| `zenodo_ies` | Two Excel workbooks under `original/`. | `REAL_MEASURED` | `VERIFIED_WITH_LIMITATIONS` | 24 numbered columns, no timestamps, no authoritative column mapping or units. |

Original archives and direct downloads were inventoried with file size and SHA-256 in the generated JSON audits under `datasets/audits/`. Dataset-specific descriptions are in each raw folder’s `DATASET_INFO.md`. The full quality and extraction details are in [DATASET_AUDIT_REPORT.md](DATASET_AUDIT_REPORT.md).

## Processing state

Existing Phase 4 artifacts are present only for the 2025 boiler and Zenodo. Existing Phase 5–10 outputs remain in their respective `data/processed/` directories. No dataset was reprocessed, no model was trained, and these outputs were not changed by this audit.

## Phase 13 canonical integration update

The verified OpenML and UCI series are exposed through the read-only canonical series API. OpenML source column unit notation is preserved literally; pressure basis and “ton” basis are unresolved and no conversions are applied. UCI `Usage_kWh` is documented as electrical consumption, never as thermal demand. See [PHASE13_REAL_DATA_INTEGRATION_REPORT.md](PHASE13_REAL_DATA_INTEGRATION_REPORT.md) and `datasets/mappings/canonical_real_fields.json` for field-level evidence and gates.
