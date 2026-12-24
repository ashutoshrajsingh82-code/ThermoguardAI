# ThermoSync Dataset Acquisition Report

## Decision summary

No current local dataset provides a verified measured industrial heat source and load pair with equipment identities, compatible units, timestamped operation, load demand, exchanger constraints and source capacity. The existing measured-readiness endpoint must remain `INSUFFICIENT_VERIFIED_DATA`; synthetic scenarios remain separate.

## Local candidates audited

| Local dataset/files | Classification and available evidence | ThermoSync decision |
|---|---|---|
| `data/raw/zenodo_ies/original/steam_G.xlsx`, `steam_P.xlsx` | `REAL_MEASURED`; 4,332 records and 24 numbered columns in each workbook. Dataset-level description says steam/compressed-air flow and pressure. The local audit has no verified numbered-column meanings, units, timestamps or equipment identity. | Exclude from source/load extraction and measured matching. Ask authors for complete column dictionary, units, timestamp semantics and boundary/equipment definitions. |
| `data/raw/boiler_2025/` completed and uncompleted Xin'an exports | `REAL_MEASURED` source variants with 5-second timestamps and boiler tag names. Units, timezone and local tag semantics remain unresolved; completed source uses documented imputation. | Exclude from physical recovery matching. Keep variants separate; obtain the paper supplement/tag-unit/boundary definitions and documented measurement provenance. |
| `data/raw/openml_boiler/` | `REAL_MEASURED` boiler measurements; source labels include water input and steam output, one-minute cadence. Literal source units preserve unresolved ton and pressure basis. No site load, exhaust source boundary, exchanger or schedule. | Useful boiler series only; not a heat-source/load pair. No source/load records emitted. |
| `data/raw/uci_steel/` | `REAL_MEASURED` electricity `Usage_kWh`, 15-minute cadence. Electrical consumption is not thermal load. | Exclude from thermal loads. Never convert electricity to thermal demand without an independently measured conversion process. |
| `data/raw/hotmaps/industrial_database/` | Aggregated/modelled/estimated industry and site context. Local audit reports 5,029 rows × 18 columns and 14,211 blanks. Not time-resolved telemetry. | Sector context only. Not an operational source or load record. |
| `data/raw/hotmaps/industrial_benchmarks/` | Literature/sector benchmarks, 64 × 24 with 829 blanks per local audit. | Benchmark only; not measured source/load data. |
| `data/raw/hotmaps/steam_generation/` | Modeled technology information, 450 × 25 and 435 duplicate rows per local audit. | Technology context only; not site telemetry. |
| `data/raw/hotmaps/load_profiles/paper/` | Generic modeled load profile, 26,784 × 6; `load` is unitless per local documentation. | Cannot supply a measured load or physical power. |
| `data/raw/lbl_boiler/` | `SIMULATED_BENCHMARK`; EnergyPlus–Modelica hot-water plant with source-documentation and semantic model. | Simulation benchmark only. Do not mix with measured sources/loads. |
| `data/raw/slide/` | `SIMULATED_BENCHMARK` repository examples; full benchmark corpus absent. | Not relevant to measured heat matching. |
| `datasets/synthetic/digital_twin_scenarios.jsonl` and Phase 6/8 outputs | `DIGITAL_TWIN_SYNTHETIC`; explicit assumed proxy values. | Retain for scenario testing only. No value may populate measured fields. |

## Public acquisition candidates

These sources can improve research/benchmark coverage, but none automatically unlocks site-specific industrial optimisation.

| Candidate | Source evidence / license | Potential use and limitation | Acquisition recommendation |
|---|---|---|---|
| XAI4HEAT SCADA Dataset 2024 (Mendeley DOI `10.17632/2mwc6x6kwb.1`) | Source paper describes real SCADA from five residential district-heating substations, hourly for five heating seasons, with primary/secondary supply/return temperature, energy transmission, and outdoor temperature. Mendeley record reports CC BY 4.0 in its source metadata. | Valuable measured heat-network source/load methodology benchmark with identities and thermal series. It is residential district heating, not industrial waste heat; do not call an industrial dataset. Exact flow/energy column units and timestamp timezone must be checked in downloaded data dictionary before mapping. [Paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC11815968/), [dataset record](https://data.mendeley.com/datasets/2mwc6x6kwb/1). |
| E.ON ERC borehole heat exchanger monitoring (Zenodo `12724484`) | Six years, 40 borehole exchangers; raw 30-second and prepared 5-minute CSVs; inlet/outlet temperatures in °C, volume flow in L/min, supporting location file. [Zenodo record](https://zenodo.org/records/12724484). | Strong measured thermal-source/asset data for ground heat exchangers, but no paired industrial load; prepared data masks no-flow periods. Site identity is BHE/geothermal, not industrial waste heat. Could test source-side calculation separately after checksum/schema review. |
| Experimental SOFC waste-heat-recovery study (Zenodo `15183352`) | Zenodo identifies experimental hot-air heated dehydrogenation data with temperature profiles and flow rates; CC BY 4.0. [Record](https://zenodo.org/records/15183352). | Useful experiment-level heat-transfer benchmark. It simulates utilization of SOFC excess heat, and source/receiver is a lab process rather than an industrial site pair; dataset page does not establish a plant schedule or general source/load compatibility. |
| Italian foundry waste-heat SCADA described in an ORC study | Paper reports 15 weeks of half-hourly foundry SCADA temperature and mass-flow measurements, but develops a statistically simulated year from them. [Study](https://www.mdpi.com/1996-1073/9/5/335). | Potential measured source-side lead only. The local paper is not itself the raw time-series download. Contact authors for raw source export, units, timestamps, equipment boundary and license; do not ingest the paper's simulated-year values as measured records. |
| Low-temperature waste heat sources (LSBU repository) | Repository describes individual source characteristics gathered from public and literature sources, used to estimate UK low-temperature heat output. [Repository record](https://researchportal.lsbu.ac.uk/en/datasets/low-temperature-waste-heat-sources-data/). | Useful inventory/context only; compiled sources and estimates are not synchronized meter telemetry or matched operational loads. License and row-level provenance need confirmation before reuse. |

## Acquisition sequence

1. Acquire XAI4HEAT and/or E.ON BHE only as separately labelled measured benchmarks; obtain current license, archive, data dictionary, timezone, timestamp and equipment identifiers.
2. Acquire the raw foundry SCADA directly from authors only if reuse terms permit and the original measurements are available.
3. Obtain plant-specific exports for actual industrial pairing: source/load tag IDs, physical boundaries, timestamp/timezone/cadence, quality flags, inlet/outlet temperatures, flow or measured power, fluid/Cp evidence, load demand, schedules, exchanger effectiveness and approach constraints.
4. Verify source hashes and archive CRC, create staging audit, review semantic mappings, then register only source-supported fields. Do not create `real_measured` source/load inventory rows before all required evidence passes.

No external dataset was downloaded or registered in this phase. Local files were read only.
