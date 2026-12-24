# Phase 12 — Environment and Pipeline Report

**Status:** Phase 4 and Phase 10 operational and verified in the project `.venv`. **Date:** 2026-12-20.

## Environment

All Python commands used `D:\Thermoguard AI\.venv\Scripts\python.exe` (Python 3.13.4, 64-bit AMD64). The active prefix was the project `.venv`; `site.ENABLE_USER_SITE` was false. No global Python interpreter or user-site packages were used.

| Package | Verified version / result |
|---|---|
| pandas | 3.0.5 — import passed |
| NumPy | 2.5.2 — import passed |
| PyArrow | 25.0.1 — import passed; Parquet read passed |
| openpyxl | 3.1.5 — import passed; workbook reads passed |
| pytest | 8.3.5 — import and test runner passed |
| FastAPI / HTTPX / Pydantic / SQLAlchemy | 0.115.12 / 0.28.1 / 2.14.4 / 2.0.40 — imports passed |

`pip check` reports no broken requirements. The root `requirements.txt` already pinned pandas 3.0.5, NumPy 2.5.2, PyArrow 25.0.1 and pytest 8.3.5, so no dependency manifest edit was needed. Transitive packages selected on the first install were aligned to the root pins for python-dateutil, packaging, pluggy and iniconfig.

Before repair, pandas, NumPy and pytest were absent. A `pyarrow` directory and extension DLLs existed without pip distribution metadata, and import failed with `ImportError: DLL load failed while importing lib: The specified module could not be found.` Installing the pinned PyArrow wheel into the `.venv` resolved the failure. The first package download failed because the OS C: drive had about 8.4 MiB free. Retrying with pip cache disabled and temporary files directed to D: succeeded. The temporary comparison/backup material is retained in `.phase12_tmp/`.

## Dataset loading

Existing data were read without editing raw files. CSV reads used UTF-8-SIG successfully; source delimiters were respected (semicolon for Hotmaps and SLIDe, comma for other CSVs). The 17 LBNL files were streamed in chunks for the initial dimensional/type audit to limit memory use.

| Source | Load result |
|---|---|
| Scientific Data completed | `data/raw/boiler_2025/extracted/completed/xinan_completed_data.csv`: 86,400 × 31; 0 missing cells; all 86,400 `date` values parse; source cadence 5 seconds. |
| Scientific Data uncompleted | `data/raw/boiler_2025/extracted/uncompleted/xinan_uncompleted_data.csv`: 86,400 × 31; 30 missing cells; all timestamps parse at the same source cadence. |
| Zenodo steam_G / steam_P | `original/steam_G.xlsx` and `original/steam_P.xlsx`; one sheet each (`binhai_G`, `binhai_p`), 4,332 × 24, no missing cells. Pandas inferred integer and floating numeric columns; physical mappings/units remain unassigned. |
| OpenML CSV / Parquet | Both 44,643 × 8. Columns and row order match. Values match after removing the CSV’s outer apostrophes from `date_time` and interpreting the CSV `?` marker as the null represented by Parquet. Direct representations differ: CSV `date_time` is a string while Parquet is categorical; `X` is CSV string `?` versus Parquet null/object. With the documented day/month/year parse, all 44,643 timestamps parse uniquely and sorting gives exact 60-second intervals from 2013-01-08 18:58 to 2013-02-08 19:00. `X` is unavailable throughout; no target is promoted. |
| LBNL simulated boiler | All 17 CSVs load as 525,540 × 23 with parseable `Datetime` values. Eight scenarios contain source text `NAN` for both pump-power columns in every row (1,051,080 nonfinite sentinels per file; 8,408,640 total); the other nine files have none. Pandas 3 infers these sentinel-only columns as strings on default read, so the nonfinite count comes from the raw audit’s explicit sentinel classification, not pandas null count. No sentinel was changed. |
| Hotmaps | Industrial database 5,029 × 18; 14,211 literal empty cells (pandas’ default NA token recognition reports 14,218 including seven additional tokens). Industrial benchmarks 64 × 24 with 829 missing; steam generation 450 × 25 with none; paper profile 26,784 × 6 with none. |
| UCI Steel | Extracted and duplicate original CSV both load as 35,040 × 11, no missing cells; source timestamps parse. |
| SLIDe examples | `example_data.csv` 86,400 × 20 and `output_example_data.csv` 172,800 × 24; both load with no missing cells. They remain example files, not actual competition benchmark data. |

Missing data are reported, not filled. The Hotmaps chemicals directory `data/raw/hotmaps/load_profiles/chemicals/` contains no dataset file. The SLIDe training directory `data/raw/slide/extracted/DXC_SLIDe-main/data/training_data/` contains only `example_data.csv`; actual benchmark training/evaluation data remain unavailable. No replacement data were created.

## Phase 4

Command:

```powershell
.\.venv\Scripts\python.exe datasets\scripts\preprocess.py --dataset all
```

The pipeline completed for both Zenodo workbooks and both Scientific Data archives, using the Phase 11 shared resolver. Before execution, all 46 files under `data/processed/` (130,245,916 bytes) were copied to `.phase12_tmp/pre_phase12_processed/`. After Phase 4, the complete processed tree was byte-identical to that backup: **46/46 files unchanged**, with zero additions or removals. Thus the deterministic regenerated Phase 4 artifacts matched the existing reports and output files exactly. Processing rules and output schemas were not changed.

## Phase 10

Command:

```powershell
.\.venv\Scripts\python.exe datasets\scripts\phase10_validate.py
```

Final run result: **PASS**, `upstream_artifacts_modified: []`, 124 upstream raw/processed files included in the new snapshot. Phase 10 returned HTTP 200 for all six benchmarked report endpoints. The demand forecast status remains `INSUFFICIENT_VERIFIED_TARGET`; no prediction values were added. ThermoSync real-data status remains `INSUFFICIENT_VERIFIED_MEASUREMENTS`. Optimisation checked seven optimal synthetic scenarios and one input-gated scenario; maximum thermal balance residual was 0.0 kWh. Demonstrations remain `DIGITAL_TWIN_SYNTHETIC`.

The Phase 10 validation summary was regenerated and is the only retained processed-file difference from the pre-Phase 12 backup. The older Phase 10 files remain in the backup for comparison. The digital-twin demonstration output is otherwise deterministic.

## Tests

- `python -m unittest tests.test_preprocessing tests.test_pipeline_input_paths -v`: **7 passed**.
- `python -m unittest discover -s tests -v`: **57 passed**.
- `python -m pytest -q`: **57 passed**, one Starlette/AnyIO deprecation warning.
- `frontend\npm test`: **3 passed**.
- Phase 10 runner: **PASS**.
- Dependency imports and `pip check`: **PASS**.

The test suite calls the Phase 7 report builder, which rewrote `forecasting/data_suitability_assessment.json` from current audit metadata. That single test side effect was detected by the pre-run processed-file comparison and the file was restored byte-for-byte from the backup. Phase 10 was rerun after restoration, so its final integrity snapshot matches the restored upstream artifact. No Phase 7 change is retained.

## Integrity and remaining limitations

- All **54** audited raw source-file SHA-256 values still match; mismatches: 0.
- All **50** entries in the pre-existing protected Phase 10 manifest still match, resolving four relocated originals to their `original/` paths; missing or changed entries: 0.
- Existing processed artifacts: all non-Phase-10 files are byte-identical to the pre-run backup. Only `data/processed/phase10/validation_summary.json` was regenerated.
- The Phase 10 validation summary reports zero upstream changes.
- The sandbox cannot create Windows local `socketpair()` sockets (`socket.socketpair()` timed out). Starlette TestClient and the Phase 10 API benchmark therefore stalled inside the sandbox. Running Phase 10 and the full API test suite outside that restriction with the same `.venv` interpreter succeeded. No application or algorithm change was made for this sandbox limitation.
- C: remains nearly full (about 8.4 MiB available at the initial install attempt); future package operations should use adequate temporary/disk space. The project `.venv` packages needed for this work are installed and verified.
- OpenML CSV/Parquet parity is semantic after the stated source-format normalizations; their raw null encoding and column dtypes are not identical. Zenodo units and field meanings remain unresolved. No real thermal demand target or real-world optimisation inputs were added.
