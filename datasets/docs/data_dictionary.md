# Data dictionary and mapping policy

Canonical fields are added alongside, never in place of, original columns. Each normalized value must carry the source dataset, original column, original unit, normalized unit, conversion, target equipment, confidence, and known missing physical context. A missing or ambiguous source unit blocks conversion.

| Canonical field | SI unit | Meaning |
|---|---|---|
| timestamp_parsed | Source-preserving datetime | Parsed representation; retain original value and timezone semantics. Create UTC only when source timezone is verified. |
| temperature | °C | Temperature reading; absolute-temperature and temperature-difference operations must be distinguished |
| pressure | Pa | Pressure; gauge vs absolute basis must be retained in metadata |
| mass_flow | kg/s | Mass flow; convert only from verified mass-flow source units |
| heat_rate | W | Thermal power; energy totals (J/Wh) are not power and require interval-aware conversion |
| provenance_label | categorical | `REAL_MEASURED`, `SIMULATED_BENCHMARK`, or `DIGITAL_TWIN_SYNTHETIC` |
| source_dataset | registry id | Dataset identity; records from distinct plants never share an artificial timeline |

`datasets/mappings/*.json` records source-supported dictionaries separately from mappings to local columns. The LBNL simulated boiler inventory provides point names and units, recorded in `lbnl_boiler.json`; these are simulated benchmark signals. The Scientific Data paper provides a tag dictionary, but local CSV headers differ by a trailing `#` and include a spelling mismatch, so the source tags have not been aligned to CSV columns. Zenodo's numbered workbook columns remain unmapped despite workbook inspection. OpenML has no documented target and its `X` field is entirely missing. No normalized conversions are authorized by these records.

Phase 13 adds `canonical_real_fields.json` for only source-supported OpenML and UCI fields. OpenML's exact source header unit strings are retained (including unresolved ton and pressure basis); timestamp parsing removes the CSV's outer apostrophes and sorts records chronologically, without timezone localization. UCI `Usage_kWh` is explicitly electrical energy. The canonical API does not reinterpret either source as plant thermal demand. Raw source columns and files are unchanged.

## Phase 4 status

Processed outputs preserve raw columns and provenance. Missing values are not imputed, duplicate rows are flagged and retained, nonfinite numeric sentinels are nulled and counted, and IQR outliers are reported without clipping. Generic causal signal features are available for the Scientific Data boiler channels, while physical meanings/units remain pending. Zenodo time features and all unit conversions remain pending because row timestamps and column mappings are not verified. See [preprocessing_phase4.md](preprocessing_phase4.md).
