# Phase 3.1 manual acquisition recovery

For current real-data scope, capability status and acquisition gates, see [REAL_DATA_AUDIT_REPORT.md](docs/REAL_DATA_AUDIT_REPORT.md), [DATASET_ACQUISITION_PLAN.md](docs/DATASET_ACQUISITION_PLAN.md), and [DATA_GAP_REMEDIATION_PLAN.md](docs/DATA_GAP_REMEDIATION_PLAN.md). These preserve the distinction among measured datasets, public/simulated benchmarks, and digital-twin synthetic scenarios.

New source files can be checked without copying or changing them using `python -m datasets.scripts.stage_audit --dataset-id <id> --source <file> [--source <file> ...]`. The command writes a staging JSON report under `data/staging/audits/` by default, refuses to overwrite an existing report, and rejects output paths inside `data/raw/` or `data/processed/`. It records hashes, tabular/archive integrity and schema diagnostics; mappings remain unresolved until documented review.

ThermoSync source candidates and their pending metadata are tracked separately in `registry/thermosync_acquisition_candidates.json`. See the [ThermoSync acquisition report](docs/THERMOSYNC_DATASET_ACQUISITION_REPORT.md), [field mapping report](docs/THERMOSYNC_FIELD_MAPPING_REPORT.md), and [measured compatibility report](docs/THERMOSYNC_MEASURED_COMPATIBILITY_REPORT.md).

## Browser download and import

Use the source URLs in `registry/datasets.json` (including the original linked repository pages). Download the original source artifact in your browser; do not rename columns or edit files. For restricted LBNL downloads, complete the source site's own request form. Keep separate files such as the Scientific Data incomplete and completed variants; never replace the incomplete original. Final organized locations and exact missing resources are in `docs/DATASET_INVENTORY.md` and `docs/DATASET_ORGANISATION_REPORT.md`.

Put files into the requested manual staging directories:

- `data/raw/zenodo_ies/`
- `data/raw/boiler_2025/`
- `data/raw/openml_boiler/`
- `data/raw/slide/`
- `data/raw/lbl_boiler/`
- `data/raw/hotmaps/`
- `data/raw/uci_steel/`

Manual imports are for staging new downloads only. The current organized sources are under `data/raw/<dataset>/original/` and extracted copies under `extracted/`; don't re-import or make extra copies of already audited files. For a new download, register staged originals into the existing data layout without overwriting conflicts:

```powershell
python datasets/scripts/import_manual.py --dataset zenodo_ies --source-dir data/raw/zenodo_ies
python datasets/scripts/import_manual.py --dataset scidata_boiler --source-dir data/raw/boiler_2025
python datasets/scripts/import_manual.py --dataset openml_41170 --source-dir data/raw/openml_boiler
python datasets/scripts/import_manual.py --dataset slide --source-dir data/raw/slide
python datasets/scripts/import_manual.py --dataset lbnl_boiler --source-dir data/raw/lbl_boiler
python datasets/scripts/import_manual.py --dataset hotmaps --source-dir data/raw/hotmaps
python datasets/scripts/import_manual.py --dataset uci_steel --source-dir data/raw/uci_steel
```

Import writes to `data/raw/<canonical-id>` and records SHA-256/import outcomes in `manual_import_manifest.json`. A same-name conflict with different content is left untouched and reported. You can audit staging files directly too; the auditor scans both `datasets/raw` and `data/raw`.

## Regenerate reports

```powershell
python -m pip install pandas openpyxl
.\.venv\Scripts\python.exe datasets\scripts\audit.py
.\.venv\Scripts\python.exe datasets\scripts\reports.py
```

The audit records file integrity, format, workbook sheet/table shape, columns, dtypes, missingness, duplicates, unique values, numeric summaries and IQR outliers, timestamp ranges, duplicate timestamps and observed intervals when timestamp columns are parseable. Archives are inventoried without extraction. Imputed/completed variants are identified by filenames and official documentation; row-level imputation cannot reliably be inferred from values alone and must be recorded from source metadata or a source-provided mask. Phase 4 and Phase 10 now resolve the organized boiler ZIP and Zenodo workbook paths through `scripts/input_paths.py`. See `docs/PHASE11_PATH_COMPATIBILITY_REPORT.md`.

No mapping is labeled verified unless both the variable semantics and original unit are confirmed from source documentation. Until files and documentation are present, mapping report entries stay pending. The compatibility matrix is about task suitability, not proof of a current local file; its `local_status` prevents pending sources from appearing acquired. Dataset timelines remain separate. Twin data remains `DIGITAL_TWIN_SYNTHETIC`; benchmark data remains `SIMULATED_BENCHMARK`.

Reports are written under `datasets/audits/`; acquisition outcomes are documented at `datasets/docs/acquisition_status.md`. No ML models are trained and Phase 2 simulator files are not modified.

## Phase 4 preprocessing

Run `.\.venv\Scripts\python.exe datasets\scripts\preprocess.py --dataset all` from the repository root. Outputs and reports are written to `data/processed/`. Read `docs/preprocessing_phase4.md` for policies, feature definitions, provenance, limitations, and the unit test command. The pipeline uses openpyxl and the Python standard library; tests use `unittest` so pytest is not required.

## Phase 6 ThermoSync

ThermoSync uses only labeled digital-twin synthetic values for illustrative source/load scenarios. Audited real datasets still lack verified physical mappings, units and paired operating schedules for recovery calculations. See `docs/thermosync_phase6.md`; generated assessments are separate under `data/processed/thermosync/`.

## Phase 7 Thermal Demand Forecasting

The demand forecasting assessment is under `data/processed/forecasting/`. No locally audited target has verified demand meaning, units and a suitable sampling timeline, so results remain `INSUFFICIENT_VERIFIED_TARGET`. See `docs/forecasting_phase7.md`.
