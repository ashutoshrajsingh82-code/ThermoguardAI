# Dataset Organisation Report

**Completed:** 2026-12-20. The initial inspection and migration plan were completed before any move. No source file was deleted, overwritten or modified; file moves were limited to dataset layout. No Phase 4–10 pipeline was run.

## Final directory tree

```text
data/
├── raw/
│   ├── boiler_2025/{original/,extracted/{completed/,uncompleted/},DATASET_INFO.md}
│   ├── hotmaps/
│   │   ├── industrial_database/{original/,documentation/,DATASET_INFO.md}
│   │   ├── industrial_benchmarks/{original/,documentation/,DATASET_INFO.md}
│   │   ├── steam_generation/{original/,documentation/,DATASET_INFO.md}
│   │   └── load_profiles/{paper/{original/,documentation/,DATASET_INFO.md},chemicals/}
│   ├── lbl_boiler/{original/,extracted/,documentation/,semantic_model/,DATASET_INFO.md}
│   ├── openml_boiler/{original/,extracted/,DATASET_INFO.md}
│   ├── slide/{original/,extracted/,DATASET_INFO.md}
│   ├── uci_steel/{original/,extracted/,DATASET_INFO.md}
│   └── zenodo_ies/{original/,DATASET_INFO.md}
└── processed/
    ├── scidata_boiler/
    ├── zenodo_ies/
    ├── steamguard/
    ├── thermosync/
    ├── forecasting/
    ├── optimisation/
    └── phase10/
datasets/
├── audits/       # per-source SHA-256 and quality inventory
├── docs/         # inventory, audit, usage map and phase docs
├── mappings/     # verified/pending variable mappings
├── registry/     # source registry
└── scripts/      # existing audit, import and pipeline scripts (unchanged)
```

## Work completed

- All seven source folders accounted for; dataset-specific `DATASET_INFO.md` files created. Hotmaps has separate information for its four available resources and a missing chemicals resource note.
- Moved 13 Hotmaps CSV/README/datapackage/descriptor files into resource-level `original/` and `documentation/` folders. Renamed the existing boiler extraction wrapper folders to `completed/` and `uncompleted/`. Moved the original LBNL semantic-model ZIP under `data/raw/lbl_boiler/original/`; its extracted TTL remains in `semantic_model/`. These were moves; content hashes were checked against the pre-migration inventory. Archives were not changed or re-extracted.
- Verified 7 ZIP archives with Python `zipfile`; all CRC checks passed. All 42 files represented as archive members were found extracted and SHA-256 identical. No unsafe paths were found. No extraction failures.
- Kept the duplicate UCI CSV copy (identical SHA-256) to avoid destructive cleanup.
- Created `DATASET_INVENTORY.md`, `DATASET_AUDIT_REPORT.md`, `DATASET_USAGE_MAPPING.md`, and this report. Updated stale individual audit JSON and the global inventory/compatibility status to reflect actual current files.
- SHA-256 hashes were generated for all raw files. The Phase 10 manifest’s 50 protected entries matched current contents (four moved originals resolved under their current `original/` paths); all 46 files in the pre-migration `data/processed/` snapshot were byte-for-byte unchanged.

## Dataset availability and blockers

| Dataset | Organized | Extraction | Status / next action |
|---|---|---|---|
| boiler_2025 | Yes | Existing extracts verified; no re-extraction needed | Units/timezone unresolved. Phase 4/10 input paths now resolve through the shared project-root-relative path configuration. |
| hotmaps | Yes, by resource | No archives present | Chemicals load-profile download is missing. Other resources are modeled/aggregated. |
| lbl_boiler | Yes | 17 CSVs and TTL verified | Simulated hot-water plant; source terms are portal-mediated. |
| openml_boiler | Yes | 8 files verified | `X` is `?` in all rows; no target metadata. Phase 12 confirmed CSV/Parquet value parity after documented serialization normalization; timestamps sort to a regular 60-second cadence. |
| slide | Yes | 11 repo members verified | Actual competition benchmark data remains a separate download and is absent. |
| uci_steel | Yes | 1 CSV verified | Electrical data only; duplicate copy retained. |
| zenodo_ies | Yes | Direct workbooks retained | Mappings, units and timestamps unknown. Phase 4/10 input paths now resolve through the shared project-root-relative path configuration. |

## Integrity and remaining actions

- Original archives/workbooks remain present and unmodified. Primary checksums and all per-file checksums are in `datasets/audits/`.
- No source file failed extraction; no archive is corrupt or encrypted.
- No fake placeholders or inferred measurements/units/labels were added.
- At organization time no packages were installed; Phase 12 later repaired the `.venv` package state. OpenML CSV/Parquet value parity was then confirmed with serialization normalization. A complete descriptive numeric-statistics pass over all 2.2 GB of LBNL CSVs was not run; streamed shape, missing, duplicate and cadence checks were completed.
- The global audit artifacts now list current paths. Phase 4 and Phase 10 use the shared path-only compatibility layer; see [PHASE11_PATH_COMPATIBILITY_REPORT.md](PHASE11_PATH_COMPATIBILITY_REPORT.md). Existing outputs remain protected and unchanged.
- Hotmaps chemicals profile and SLIDe actual competition files require source downloads. No model training or preprocessing was performed.

## Later audit/integration updates

Phase 12 resolved the environment blocker described in the original organization snapshot. Phase 13 exposes six documented OpenML source fields and UCI electricity consumption through a checksum-verified read-only series adapter; this does not promote OpenML steam output to plant demand. See [PHASE13_REAL_DATA_INTEGRATION_REPORT.md](PHASE13_REAL_DATA_INTEGRATION_REPORT.md) for current states and boundaries.
