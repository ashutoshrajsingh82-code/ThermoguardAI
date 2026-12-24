# ThermoGuard AI Real Data Audit

Audit basis: existing registry, source and dataset audit JSON, canonical mapping registry, model metadata, route implementations and dashboard bindings in this checkout. This report records repository evidence only; it does not imply that newly downloaded sources were independently verified during this pass.

## Provenance inventory

| Source | Classification | Local evidence | Verified use | Limits |
|---|---|---|---|---|
| Scientific Data / Xin'an boiler (`boiler_2025`) | `REAL_MEASURED` | Completed and uncompleted 86,400 × 31 variants; separate archives and extracted CSVs | Generic time-series screening and Phase 4 preprocessing | 5 s timestamps; timezone and tag units unresolved; completed series has source imputation; not a verified demand signal |
| OpenML 41170 TUPRASBoilerData | `REAL_MEASURED` | CSV/Parquet representations and source metadata; 44,643 rows after chronological sort | Source-specific one-step steam-output and boiler field series | `X` is `?`; steam-output is not verified plant demand; ton and pressure bases unresolved |
| UCI Steel Industry Energy Consumption | `REAL_MEASURED` | 35,040 source rows; timestamp and `Usage_kWh` source definition | Source-specific 15-minute one-step electrical-consumption model | Electrical energy, not steam/thermal demand; source timestamps have no timezone |
| Zenodo Industrial Park IES | `REAL_MEASURED` | `steam_G.xlsx`, `steam_P.xlsx`; 4,332 rows × 24 columns each | None until tags and units are documented | Numbered columns; no proven timestamps or mappings |
| LBNL boiler plant | `SIMULATED_BENCHMARK` | 17 CSV members, source PDF and semantic model | Separate simulated fault-scenario classifier | EnergyPlus–Modelica hot-water system; not real industrial steam; input engineering units not fully verified |
| SLIDe | `SIMULATED_BENCHMARK` examples | Repository code and example inputs/outputs | No validated benchmark model | Actual competition corpus and labels are absent |
| Hotmaps resources | `AGGREGATED_BENCHMARK` / modeled | Industrial database, benchmarks, steam-generation technology data, generic load profile | Context only | Aggregated/estimated/modelled, not plant telemetry; chemicals/petrochemicals profile absent |
| ThermoGuard digital twin | `DIGITAL_TWIN_SYNTHETIC` | Phase 6/8/10 scenario fixtures and generated reports | Scenario demonstrations and constrained synthetic optimisation | Never an observed plant state or savings measurement |

Dataset-level file lists, recorded hashes, archive checks and extraction details remain in `datasets/audits/` and `datasets/registry/datasets.json`. Canonical field mappings remain in `datasets/mappings/canonical_real_fields.json`; no mapping is added by this audit.

## Existing integration audit

- The read-only data integration API serves the audited catalogue, capability matrix, and only explicitly registered OpenML/UCI canonical series. It reports provenance and refuses unsupported series.
- Phase 14 model routes expose OpenML boiler steam-output (one sample at 60 seconds), UCI electricity consumption (one sample at 900 seconds), and a separate LBNL simulated classifier. They are not plant-demand models.
- Phase 7 returns `INSUFFICIENT_VERIFIED_TARGET` for 15/30/60-minute plant demand. No valid plant demand target is currently registered.
- SteamGuard consumes boiler benchmark history for statistical candidates and quality screening. Candidates are not confirmed faults; there are no field-validated labels.
- ThermoSync and optimisation use digital-twin synthetic fixtures. No measured site source/load pair, exchanger specification, aligned demand or supply capacity is registered.
- Digital Twin is synthetic-only. No equipment/tag registry backed by a verified live plant connection exists.
- Copilot uses local reports and synthetic what-if solver inputs. It has no plant telemetry integration.
- Performance APIs separate static historical software benchmarks from worker-local counters. No verified live plant or fleet telemetry is reported.
- The dashboard contains explicitly labelled synthetic scenario views and static historical benchmark values. Source forecast requests are model-specific; the plant demand gate is distinct.

## Readiness matrix

| Capability | Current status | Evidence / blocker |
|---|---|---|
| Plant thermal/steam demand forecasting | `INSUFFICIENT_VERIFIED_TARGET` | No dataset with verified plant demand meaning, units and suitable timestamp contract |
| OpenML steam-output continuation | Source-specific, one-step | Trained artifact + source series; boiler output is not site demand |
| UCI electrical-consumption continuation | Source-specific, one-step | Trained artifact + held-out chronological evaluation; electrical target only |
| LBNL fault scenario classification | Simulated benchmark only | Group-held-out source-labelled simulation scenarios, not real faults |
| Generic boiler anomaly/sensor screening | Partial | Timestamped measured benchmark series; tag identity/units/field labels incomplete |
| Confirmed fault diagnosis / steam-trap diagnosis | Not available | No real labeled fault outcomes or trap-identified measurements |
| Steam loss / leak quantification | Insufficient | No validated common mass-balance boundary and complete flow/condensate/blowdown terms |
| Measured ThermoSync recovery | Insufficient | No verified site source/load temperatures, flows, schedules and exchanger properties |
| Measured optimisation/savings | Insufficient | No verified loads, recovery inputs, external supply limits, tariffs or measured baseline |
| Real-time measured digital twin | Not available | No authenticated read-only equipment telemetry connection or tag registry |
| Copilot report explanation | Partial | Existing local reports are retrievable; measured numerical evidence remains narrow |

## Exact unlock inputs

Acquire a site-approved read-only historian export or API contract with stable equipment/tag identifiers, documented tag meanings, engineering units and unit basis, timezone, timestamp quality, sampling cadence, calibration/quality flags, and source-boundary mapping. For demand forecasting, provide observed plant thermal/steam demand distinct from boiler production, with at least enough regular history for chronological train/validation/test evaluation. For heat recovery, provide synchronized source and load inlet/outlet temperatures, mass or volume flow with documented density assumptions (or measured thermal power), fluid heat capacity/source, exchanger effectiveness and minimum approach, schedules, availability, external supply capacity, and actual measured demand. For supervised faults, provide independently confirmed fault labels and event times tied to the same equipment and sensors. For savings, provide a measured baseline/intervention period and applicable tariffs/cost basis.

No missing measurements, units, labels, timestamps or metrics were filled in during this audit.
