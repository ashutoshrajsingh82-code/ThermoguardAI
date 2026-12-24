# ThermoSync Field Mapping Report

No new field mapping is approved by this report. Mappings below reflect current local evidence and state why candidate fields cannot enter a measured ThermoSync source/load record.

| Dataset / source field | Evidence-backed meaning | Unit / time | Identity and boundary | ThermoSync role |
|---|---|---|---|---|
| Zenodo `steam_G.xlsx`, `steam_P.xlsx`: columns 1–24 | Dataset record describes steam and compressed-air flow/pressure, but does not map workbook column numbers | Column units and row timestamp semantics unverified | Equipment IDs and measurement boundary unverified | **Unmapped; rejected** |
| Xin'an boiler tag columns | Boiler sensor/tag fields and timestamp series are present; completed/uncompleted source versions are separate | 5-second timestamp cadence; timezone and per-tag units unresolved | Specific source/load boundary and pairing not verified | **Unmapped for thermal balance; rejected** |
| OpenML `wf.rate.ton.h.` | WaterInput flow by source label | `ton/h` literal notation; ton basis unresolved; 60-second timestamp; timezone unknown | Boiler water inlet field, not a waste-heat source/load flow boundary | **Not mapped to ThermoSync** |
| OpenML `wtempreture..C.` | WaterInput temperature by source label | °C literal source label; 60-second timestamp; timezone unknown | Boiler inlet field, no paired recovery boundary | **Not mapped to ThermoSync** |
| OpenML `sf.rate.ton.h.` | SteamOutput flow by source label | `ton/h` literal notation; ton basis unresolved; 60-second timestamp; timezone unknown | Boiler output is not a verified load demand or waste-heat source boundary | **Not mapped to ThermoSync** |
| UCI `Usage_kWh` | Industrial electrical energy consumption | kWh; 900-second cadence; timezone unknown | Steel facility electricity; no thermal asset identity | **Explicitly excluded as thermal load** |
| Hotmaps industrial database fields | Aggregated/estimated industrial site/process characteristics, as described in local package docs | Non-operational/aggregated fields; no aligned time series | Records are context/industry estimates, not verified live equipment | **Benchmark context only** |
| Hotmaps industry benchmark fields | Sector/literature benchmark values | No equipment-level timestamps | No identified source/load pair | **Benchmark only** |
| Hotmaps steam-generation technology fields | Modeled technology data | Technology parameters, not time-resolved operational measurements | Generic technology identity, not local plant equipment | **Modeled only** |
| Hotmaps paper load profile `load` | Generic paper load fraction | Unitless per local `DATASET_INFO.md`; 26,784 rows do not establish an absolute power unit | Generic profile, no plant/load identity | **Rejected as measured load** |
| LBNL boiler signals | Simulated hot-water plant sensor channels | Source documented benchmark fields; not validated industrial process tags | Simulation assets, no real plant pairing | **`SIMULATED_BENCHMARK` only** |
| ThermoSync digital-twin source/load objects | Explicit scenario assumptions/calculations | Synthetic values and 24-hour assumed schedule | Twin-only identifiers | **`DIGITAL_TWIN_SYNTHETIC` only** |

## Canonical measured record contract

A future source record must include: `dataset_id`, `source_file`, `source_sha256`, `source_row_number`, `equipment_id`, `source_boundary_id`, `timestamp` with encoded/source timezone status, `quality_status`, `provenance_label=REAL_MEASURED`, `temperature_in` and (where required) `temperature_out` with explicit supported units, plus either measured `available_thermal_power` in kW or `mass_flow` in kg/s and documented `specific_heat_capacity` in J/(kg*K). Schedule intervals must reference the same time basis as the observations.

A future load record must include: `dataset_id`, source hash/row, `equipment_id`, `load_boundary_id`, timestamp/timezone status, quality status, `provenance_label=REAL_MEASURED`, measured `required_thermal_power` in kW and required/minimum supply temperatures in °C or K, plus schedule intervals on the same time basis.

Every value must carry source column, source unit, unit status, transformation history and measured/calculated/assumed status. The measured path rejects all `ASSUMED` and non-real provenance quantities. Unknown values remain null; no inference or synthetic fallback is allowed.
