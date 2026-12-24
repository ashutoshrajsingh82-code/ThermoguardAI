# Dataset acquisition status — Phase 3.1 verification

Verified from local files on 2026-12-20 (Asia/Calcutta). Raw source files are in the organized `data/raw/<dataset>/original/` and `extracted/` directories. SHA-256 and file-level audits are in `datasets/audits/`; the full audit is `datasets/docs/DATASET_AUDIT_REPORT.md`.

## Acquired and audited

- **Zenodo industrial park (real measured):** `data/raw/zenodo_ies/original/steam_G.xlsx` (491,767 bytes; SHA-256 `46dcc92ad52068a2f92a687bec81d93cfb38494a173938199009de389b2f3dae`) and `steam_P.xlsx` (887,577 bytes; SHA-256 `cc599f6f6bacb2ce5da6a6e59c287360168fd864271b97bbcbb76ffeafb2f955`). Each has one sheet (`binhai_G` / `binhai_p`), 4,332 rows, numbered columns 1–24, no missing cells or duplicate rows, and no row timestamps. Meaning/unit mappings stay unassigned.
- **Scientific Data 2025 boiler dataset (real measured):** original ZIPs are in `data/raw/boiler_2025/original/`, with completed and uncompleted CSV extractions in separate `extracted/` folders. Each CSV has 86,400 rows × 31 columns and 5-second source-naive timestamps, with zero duplicate timestamps. Completed version has no missing values; local uncompleted audit finds 30 missing cells in `YJJWSLL.AV_0#`. Paper documents AutoReg imputation for the completed version. Tag units and timezone remain unverified.
- **Other acquired datasets:** Hotmaps resources, LBNL, OpenML 41170, SLIDe example repository and UCI Steel are now present. Their formats, exact quality findings, sources and limitations are in `datasets/docs/DATASET_INVENTORY.md` and `DATASET_AUDIT_REPORT.md`.

## Phase 4 preprocessing

Preprocessing is complete for both Zenodo workbooks and both separate 2025 boiler variants. Processed files, per-source reports, feature dictionaries, and validation summaries are under `data/processed/`. Boiler source timestamps remain timezone-naive because the paper does not establish a timezone. Missing values were not imputed; the completed and uncompleted versions remain separate. No models were trained. See `datasets/docs/preprocessing_phase4.md`.

## Missing source downloads and limitations

Hotmaps chemicals load-profile files and SLIDe’s actual competition training/evaluation data are absent. SLIDe repository examples are not benchmark training data. LBNL is simulated hot-water data; Hotmaps is modeled/aggregated context; UCI Steel is electrical consumption. OpenML, LBNL, SLIDe and UCI files have been checksum inventoried. No substitutes were used.

Report files were regenerated after audit. Compatibility indicates task suitability, not a claim that pending data has been acquired. No mapping is promoted to verified until original units and meanings are supported by documentation. No unrelated plant timelines were merged, and no ML training was run.

## Phase 5 SteamGuard

Per-variant statistical anomaly and sensor-quality candidate reports, evaluation metadata, provenance, classification gate, and mass-balance assessment are under `data/processed/steamguard/`. Steam-loss status is `INSUFFICIENT_DATA`; no leak or steam-trap failure is asserted. The baseline results have no verified event labels, and Isolation Forest was skipped because NumPy and scikit-learn are unavailable in the project `.venv`. See `datasets/docs/steamguard_phase5.md`.

## Phase 6 ThermoSync

The real measured dataset inventory remains unchanged: no source/load physical mapping or units were sufficiently verified to calculate real recovery potential. The separate ThermoSync assessment uses the explicitly synthetic digital-twin baseline only and reports assumptions and unresolved measurements. See `datasets/docs/thermosync_phase6.md`; generated outputs are in `data/processed/thermosync/`.

## Phase 7 Thermal Demand Forecasting

The inventory/mapping review found no verified measured thermal or steam demand target with both units and suitable temporal metadata. The 2025 boiler sample cadence is documented at 5 seconds but its tag mappings/units remain pending; Zenodo columns are unmapped and timestamp-free. Forecasting outputs therefore report `INSUFFICIENT_VERIFIED_TARGET` for all horizons and contain no fitted model or metrics. See `datasets/docs/forecasting_phase7.md`.

## Phase 8 Joint Thermal Energy Optimisation

No verified industrial source/load capacities or demand forecast are available, so measured-data optimisation remains `INSUFFICIENT_VERIFIED_INPUTS`. The separate optimization scenarios use synthetic twin inputs and Phase 6 synthetic recovery capacities, with advisory SteamGuard candidate counts and no automatic failure assumptions. See `datasets/docs/optimisation_phase8.md`; generated results are under `data/processed/optimisation/`.
