# Phase 4 — preprocessing and feature engineering

## Run

Use the project environment from the repository root:

```powershell
.\.venv\Scripts\python.exe datasets\scripts\preprocess.py --dataset all
.\.venv\Scripts\python.exe -m unittest tests.test_preprocessing -v
```

The script reads raw Excel workbooks using openpyxl and reads the selected CSV member directly from each ZIP archive. It never extracts or saves over a raw input. Processed outputs are deterministic gzip-compressed CSV files below `data/processed/`; each output has a JSON report, and each dataset directory has a feature dictionary and validation summary.

## Cleaning and validation policies

- Missing values are retained; no imputation is performed. This keeps the Scientific Data completed and uncompleted versions distinct and preserves the uncompleted variant's gaps.
- Exact duplicate source rows are retained and flagged. No observations are silently removed.
- Numeric NaN/Inf sentinels are written as empty values and counted. No numeric bounds are invented to define invalid values.
- Tukey 1.5-IQR counts are reported as diagnostics only. Statistical outliers are neither clipped nor removed.
- Original columns and timestamp strings are retained. A parsed timestamp is added only for the boiler data. The publication reports five-second sampling but does not state a timezone; the processed timestamp stays naive and carries `naive_source_timezone_unknown` in its report. No UTC conversion is made.
- The boiler variants each receive their own chronological 80/20 evaluation partition without shuffling. This is metadata only; no model or fitted transform is created. Features at a row use only earlier observations. The history before the test boundary can supply causal context, as it would in a live stream.
- Zenodo workbook columns remain numbered and have no row timestamps. The Zenodo record does not map those columns or state their units, so the outputs are row-preserving quality/provenance files only. Time-based feature engineering and physical conversions are pending.

## Engineered features and limits

For each of the 30 recorded boiler sensor channels, both source variants receive a one-sample lag, a 12-sample lag, a rolling mean and sample standard deviation over the 12 preceding samples, and a rate over the prior two samples divided by the observed elapsed seconds. The 12-sample window is one minute at the source-confirmed five-second cadence. All windows exclude the current row. Warm-up rows and missing histories remain empty.

These are generic signal features tied to the recorded sensor tags; their tag meanings and physical units remain pending an authoritative variable mapping. Rate features therefore have unknown source-units per second. No derived feature is given a physical interpretation. See `feature_dictionary.json` for each dataset's definitions and pending work.

## Output map

- `data/processed/zenodo_ies/steam_G_preprocessed.csv.gz`
- `data/processed/zenodo_ies/steam_P_preprocessed.csv.gz`
- `data/processed/scidata_boiler/xinan_completed_data_preprocessed.csv.gz`
- `data/processed/scidata_boiler/xinan_uncompleted_data_preprocessed.csv.gz`
- `*.report.json`: source hashes, row counts, missing/invalid/duplicate/outlier counts, timezone and split details.
- `feature_dictionary.json`: feature definitions, semantic limits and pending features.
- `validation_summary.json`: row preservation, source/output hashes, and separation checks.

The completed and uncompleted boiler files are never combined. No Zenodo or boiler timeline is joined to another source. No model is trained in Phase 4.

## Source documentation

The 2025 boiler paper describes five-second samples, the completed file as AutoReg-imputed, and the uncompleted file as retaining missing values: [Hu et al., Scientific Data 12, 742 (2025)](https://doi.org/10.1038/s41597-025-05096-4). The Zenodo record describes steam and compressed-air flow and pressure at the dataset level, without numbered-column mappings or units: [Zenodo record 13927178](https://zenodo.org/records/13927178).
