# Phase 11 — Pipeline Path Compatibility Report

**Status:** Complete. **Date:** 2026-12-20. Changes are limited to raw-input path resolution, tests, and documentation. No pipeline was executed and no processed artifact was written.

## Audit findings

The organized raw files are stored below `original/`, but Phase 4 (`datasets/scripts/preprocess.py`) and Phase 10 (`datasets/scripts/phase10_validate.py`) previously addressed them at dataset-root level:

| Input | Outdated lookup | Organized lookup |
|---|---|---|
| Zenodo G workbook | `data/raw/zenodo_ies/steam_G.xlsx` | `data/raw/zenodo_ies/original/steam_G.xlsx` |
| Zenodo P workbook | `data/raw/zenodo_ies/steam_P.xlsx` | `data/raw/zenodo_ies/original/steam_P.xlsx` |
| Boiler completed archive | `data/raw/boiler_2025/xinan_completed_data.csv.zip` | `data/raw/boiler_2025/original/xinan_completed_data.csv.zip` |
| Boiler uncompleted archive | `data/raw/boiler_2025/xinan_uncompleted_data.csv.zip` | `data/raw/boiler_2025/original/xinan_uncompleted_data.csv.zip` |

The same four stale paths were found in each script. A repository-wide search found no other executable Phase 4/10 references to those old locations. Existing raw `manual_import_manifest.json` records retain historical `source_path`/`target_path` strings (including original machine-specific source paths); they are provenance records and were not changed.

## Implementation

- Added `datasets/scripts/input_paths.py` with a single mapping of logical input names to project-relative paths. The project root is derived from the module location, not the current directory or a machine-specific absolute path.
- Updated Phase 4 workbook and ZIP reads and Phase 10 read-only preprocessing benchmarks to use that resolver.
- Preserved all row transforms, feature definitions, benchmark computations, train/test behavior, output formats, validation and write destinations.
- Added `tests/test_pipeline_input_paths.py` for existence, project-root anchoring, working-directory independence and unknown-key behavior.
- Updated path warnings in the README, dataset information files and audit/organization documentation.

## Validation performed

Commands ran with `.venv\Scripts\python.exe`:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_pipeline_input_paths -v
.\.venv\Scripts\python.exe -c "import datasets.scripts.preprocess, datasets.scripts.phase10_validate; print('pipeline modules import successfully')"
```

Results:

- Path-resolution tests: **3 passed**.
- Phase 4 and Phase 10 modules: imported successfully; neither pipeline was invoked.
- Protected Phase 10 artifact snapshot: **50/50 SHA-256 matches**. Four original raw-file manifest paths were resolved to their current `original/` locations before comparing.
- No raw dataset or processed artifact was changed by this phase.

## Limitations

The full preprocessing and Phase 10 pipelines were deliberately not run, as requested. This isolates path compatibility from output regeneration. The environment still lacks working `pandas`; `pyarrow` previously failed to load its native DLL. The pinned requirements include both dependencies, but no packages were installed or changed for this phase. These issues do not block the standard-library path tests or the shared resolver. They may still block other data operations that depend on those libraries.
