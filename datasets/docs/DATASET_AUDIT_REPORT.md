# ThermoGuard AI Dataset Audit Report

**Audit date:** 2026-12-20. **Scope:** every file under `data/` and `datasets/`, all seven `data/raw/` dataset roots, archives and extracted content, current audit/mapping/registry material, and dependencies used by Phases 4–10. Raw source content was read only apart from filesystem reorganization moves documented below. No processed artifact was written.

## Summary

- All seven dataset folders are accounted for. 69 files were present under `data/raw/` before adding this documentation; source bytes were preserved during moves.
- Seven ZIP archives were examined with Python `zipfile`: both Scientific Data archives, LBNL dataset ZIP, LBNL TTL ZIP, OpenML archive, SLIDe repository archive and UCI archive. All passed CRC checks; no traversal paths were found. Their 42 non-directory members each have byte-identical extracted counterparts (42/42).
- One identical duplicate pair exists: the UCI CSV in its extracted directory and a copy under the source archive’s `original/` tree. Neither copy was removed.
- No chemicals Hotmaps load-profile archive or CSV was found. SLIDe’s actual competition training/evaluation dataset is also not present separately; its repo’s example input/output is present.
- SHA-256 recorded for every present raw file in `datasets/audits/<dataset>.json`; primary archive/workbook hashes are also listed below.
- Existing Phase 4–10 outputs were preserved. Phase 10’s pre-existing 50-file integrity baseline was checked: 50/50 match by hash, allowing four files to be resolved at their current `original/` paths.

## Dataset audits

### 1. Scientific Data 2025 boiler — `boiler_2025`

**Status:** `VERIFIED_WITH_LIMITATIONS`; **origin:** `REAL_MEASURED`.

Two ZIP archives remain under `data/raw/boiler_2025/original/`:

| Archive | Bytes | SHA-256 | CRC / extracted check |
|---|---:|---|---|
| `xinan_completed_data.csv.zip` | 5,516,372 | `fba3a44c0d58f3267347abb494660c221ddd58c5f0b93883df5ebaf00eb54e3e` | Pass; both CSV and `__MACOSX` member match extracted copies |
| `xinan_uncompleted_data.csv.zip` | 5,516,334 | `1d71829dab7f57b19a7609909a6fee2c5ef4a58863372b609065d99ada398a20` | Pass; both CSV and `__MACOSX` member match extracted copies |

Each CSV is 86,400 × 31, has 0 duplicate rows and a source-naive `date` field with 86,400 unique timestamps at 5-second intervals. Coverage: 2022-03-27 14:28:54 to 2022-04-01 14:28:49. Completed data has no missing cells; uncompleted data has 30 missing entries in `YJJWSLL.AV_0#` per local audit. Hu et al. document AutoReg completion using the preceding 10,000 observations. Source timezone is not specified. Variable descriptions exist in the publication, but local unit metadata is not sufficient to assign per-tag units. The local registry identifies the data record as CC0; verify the Figshare record terms before redistribution (the article itself has a separate CC BY-NC-ND article license). The CSV extraction wrapper directories were renamed to `completed/` and `uncompleted/`; bytes and original ZIPs are unchanged.

### 2. Hotmaps resources — `hotmaps`

**Status:** `PARTIALLY_AVAILABLE`; **origin:** modeled/aggregated/literature-derived. No resource is direct plant telemetry.

| Resource | Rows × columns | Missing | Duplicates | Source metadata / quality |
|---|---:|---:|---:|---|
| Industrial database | 5,029 × 18 | 14,211 blank cells | 0 | 2014 annual, georeferenced EU28 + Norway; fuel demand and excess heat in GWh/year, production tonnes/year, emissions tonnes/year. Derived from emissions/production and benchmark models; uncertainty/system boundaries noted by source. CC BY 4.0. |
| Industry benchmarks | 64 × 24 | 829 blank cells | 0 | Generic process literature benchmarks. Specific fuel/electricity consumption in GJ/t; share fields in a.u.; one source value in `SEC_Fuels_GJ/t` is negative (-2.01) and flagged for source review, not corrected. Source reports substantial aggregation/uncertainty. CC BY 4.0. |
| Steam-generation efficiency | 450 × 25 | 0 | 435 | Modeled technology cases by capacity/year; capacity unit kWth. Efficiency columns have blank unit fields in datapackage metadata. Repeated rows retained. CC BY 4.0. |
| Paper load profile | 26,784 × 6 | 0 | 0 | NUTS0 × process × month × daytype × hour; modeled typical-day hourly profile. `load` is unitless and requires scaling to annual demand. CC BY 4.0. |
| Chemicals/petrochemicals load profile | — | — | — | No archive, CSV, README or datapackage found; `PENDING_DOWNLOAD`. |

Hotmaps source CSVs and their README/datapackage/descriptor documents are separated under each resource’s `original/` and `documentation/`. This changes paths only; bytes are preserved. Full hashes are in `datasets/audits/hotmaps.json`.

### 3. LBNL simulated boiler plant — `lbl_boiler`

**Status:** `VERIFIED_WITH_LIMITATIONS`; **origin:** `SIMULATED_BENCHMARK`.

`LBNL_FDD_Data_Sets_Boiler_Plant.zip` is 317,766,502 bytes, SHA-256 `b182eaa660e07066a825df1acda36e3111da9882f8d3d48d0ebd56ab95c35709`; CRC passed and all 17 CSV members match extracted files. `LBNL_FDD_Data_Sets_Boiler_Plant_ttl.zip` is 713 bytes, SHA-256 `94c0ffa93e2a699ec5591543b5673b0a2a70cba54c7b04ec5f476e699399a1a3`; its single TTL matches extracted content. Inventory PDF is 474,100 bytes. Each CSV has the same types: `Datetime` as timestamp text and 22 numeric fields.

All 17 CSVs have 525,540 rows × 23 fields (Datetime + 22 points), range 2018-01-01 01:00 to 2018-12-31 23:59, exactly one-minute cadence, no blank cells, duplicate rows or timestamp duplicates. The inventory PDF documents 16 faulted cases plus one fault-free case; fault types and severities are listed in the [LBNL DATASET_INFO](../../data/raw/lbl_boiler/DATASET_INFO.md). Eight faulted files have `NaN` in both `PM_POW_1` and `PM_POW_2` for all rows (1,051,080 nonfinite values/file; 8,408,640 total), consistent with the source inventory footnote. Other signals are finite. Point units/meanings are documented by the inventory (e.g. temperature °F, flow GPM, gas/pump power kW, load kW, differential pressure in H₂O). Do not interpret these simulated labels as measured failures. The web page says 16 CSVs, while PDF and local archive list 17 (16 faulted + one fault-free); local member count was preserved. Source download page is portal-mediated; licensing/redistribution terms require source review.

### 4. OpenML TUPRAS Boiler — `openml_boiler`

**Status:** `VERIFIED_WITH_LIMITATIONS`; **origin:** source-described `REAL_MEASURED`.

`41170-master.zip` is 3,463,529 bytes, SHA-256 `63c41e3c100f74ff77b473e0c5a1354e6f6adb2f3f86c5d192494ac0240efb9f`; CRC passed and 8 non-directory files match extracted copies. Extracted files include CSV (4,057,335 bytes), Parquet (2,383,589 bytes), features/metadata/qualities JSON, README and CC0 license.

CSV and Parquet are each 44,643 × 8 with matching schema/order and matching values after normalizing CSV outer apostrophes on `date_time` and mapping `?` to missing. Raw serialization and missing representation remain different. `X` contains `?` in all rows. OpenML feature metadata calls it numeric, but no feature has `is_target=true`; no target is assigned. Timestamps parse day/month/year and sorting yields 44,643 unique timestamps from 2013-01-08 18:58 to 2013-02-08 19:00 with all intervals exactly 60 seconds. Timezone is unknown. Phase 12 confirmed `.venv` pandas and pyarrow import successfully; the prior DLL limitation is resolved. Exact file hashes are in `datasets/audits/openml_41170.json`.

### 5. SLIDe — `slide`

**Status:** `PARTIALLY_AVAILABLE`; **origin:** `SIMULATED_BENCHMARK` examples.

`DXC_SLIDe-main.zip` is 28,319,135 bytes, SHA-256 `a1342f260f647cbeae11e77c2ad332820de05d04f1529381087a72a43b281577`; CRC passed, all 11 non-directory members match extracted files. Repository includes README/license status (README and no standalone license file), diagnosis classes/scripts, requirements and examples.

`example_data.csv` is 86,400 × 20; `output_example_data.csv` is 172,800 × 24; both have no blank cells or duplicate rows. README explicitly says example data is for testing/explanation and actual benchmark data is not provided in this repository. No separately downloaded real competition training/evaluation set was found. The example output is not verified ground truth. Keep this repo’s dependencies separate from ThermoGuard `.venv`.

### 6. UCI steel electricity — `uci_steel`

**Status:** `VERIFIED_WITH_LIMITATIONS`; **origin:** `REAL_MEASURED` electrical dataset.

Archive `steel+industry+energy+consumption.zip`: 481,973 bytes, SHA-256 `d82d28b33780ff1582507fcf08ae764ff648af459d58234370c551e62aadeaef`; CRC passed. CSV: 35,040 × 11, no missing cells or duplicate rows. UCI documents CC BY 4.0 and `Usage_kWh` as industry electricity consumption; associated variables are electrical measurements and categorical/time features. It is not steam or thermal demand. The CSV spans 2018 and sorts to a 15-minute series; source row order puts the day’s 00:00 row after 23:45, so chronological sorting is required. An extra identical CSV copy under `original/steel+industry+energy+consumption/` is retained; content SHA-256 `9b1cee6f9cb9cd9df2b95814ca90a9a2ff15b7f5f1fba0fae3c643e82072eacc`.

### 7. Zenodo industrial park — `zenodo_ies`

**Status:** `VERIFIED_WITH_LIMITATIONS`; **origin:** `REAL_MEASURED`; source record CC BY 4.0.

| Workbook | Bytes | SHA-256 | Table |
|---|---:|---|---|
| `steam_G.xlsx` | 491,767 | `46dcc92ad52068a2f92a687bec81d93cfb38494a173938199009de389b2f3dae` | `binhai_G`, 4,332 × 24 |
| `steam_P.xlsx` | 887,577 | `cc599f6f6bacb2ce5da6a6e59c287360168fd864271b97bbcbb76ffeafb2f955` | `binhai_p`, 4,332 × 24 |

Both have numbered headers 1–24, no missing cells, no duplicate rows and no detected row-level timestamps. Dataset-level record text says steam/compressed-air flow/pressure, but does not map numbered fields or provide their units. Workbook created/modified properties are not row-level time data.

## Extraction and integrity status

- **ZIP archives tested:** 7; all readable, CRC clean; unsafe traversal paths: 0.
- **ZIP members verified against extracted files:** 42/42 byte-identical. Existing extracted folder structure is preserved except the completed/uncompleted boiler wrapper names were made explicit.
- **Extraction errors:** none found. No archive was extracted again; extracted members already existed.
- **Duplicates:** one identical UCI CSV copy pair; retained.
- **Missing downloads:** Hotmaps chemicals profile; SLIDe actual competition benchmark set. No fake files created.
- **Phase artifact protection:** the original Phase 10 checksum manifest’s 50 entries all match current content; four legacy paths map to their current `original/` directory. Current entire `data/processed/` tree was also snapshotted before organization and checked unchanged after it.

## Audit execution and tool limitations

The prescribed `.venv` interpreter is active. Phase 12 confirmed pandas, pyarrow and openpyxl imports. The earlier Phase 11 pandas/pyarrow limitations are superseded; CSV/Parquet semantic comparison is complete as described above. LBNL row/shape/missing/duplicate/cadence checks were streamed with Python standard library; no full descriptive distribution pass was run for the 2.2 GB extracted CSV collection.

## Pipeline compatibility limitation

Phase 11 replaces those stale paths with one project-root-relative resolver in `datasets/scripts/input_paths.py`. The four required workbook/archive paths resolve beneath their organized `original/` directories. Algorithms and data-processing behavior are unchanged. See [PHASE11_PATH_COMPATIBILITY_REPORT.md](PHASE11_PATH_COMPATIBILITY_REPORT.md) for path tests and protected-hash results.

## Phase 13 integration scope

`canonical_real_fields.json` authorizes read-only canonical series only for source-documented OpenML and UCI fields. It preserves provenance, source timestamp text, exact source unit notation and raw-file SHA-256, and applies no unit conversion. Unmapped Scientific Data and Zenodo fields are intentionally unavailable to the series API. See [PHASE13_REAL_DATA_INTEGRATION_REPORT.md](PHASE13_REAL_DATA_INTEGRATION_REPORT.md) for API, dashboard and capability status.
