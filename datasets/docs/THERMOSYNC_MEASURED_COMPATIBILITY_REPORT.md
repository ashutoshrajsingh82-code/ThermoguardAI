# ThermoSync Measured Compatibility Report

## Outcome (updated after measured-view integration)

Status is `INSUFFICIENT_VERIFIED_DATA`. The default ThermoSync view and `/api/v1/thermosync/measured-readiness` now use explicit measured inventories, both empty because no local records meet the source/load contract. Plant recovery power and energy are null and `calculation_performed=false`. Synthetic inventories and their existing calculations are available only in the separately selected illustrative twin mode.

## Candidate pair audit

| Candidate | Pair | Result | Exact reason |
|---|---|---|---|
| OpenML boiler | WaterInput → SteamOutput | Rejected as a ThermoSync pair | Exact missing fields are now returned by the API: source/load waste-heat and thermal-demand boundaries/identities, source outlet temperature, supported mass-flow basis plus heat capacity or kW power, load kW demand, effectiveness, approach, overlapping schedules/time basis and measurement quality |
| Xin'an completed/uncompleted | Any tag pair | Rejected | Exact missing fields: authoritative tag mappings, validated units, source/load identities and boundaries, source inlet/outlet, flow plus Cp or source power, load power and temperatures, exchanger parameters, aligned schedules/time basis and quality. Variants remain separate. |
| Zenodo steam flow/pressure workbooks | Any numbered-column pair | Rejected | Exact missing fields: authoritative tag meanings, validated units, timestamp/timezone, equipment/boundary identities, source and load thermal fields, exchanger parameters, aligned schedules and quality |
| UCI `Usage_kWh` | Electricity → thermal load | Rejected | Electrical kWh is incompatible with a thermal load; missing verified thermal load kW, required/minimum temperatures, shared plant identity, source boundary and all exchanger/source thermal evidence; no electrical-to-thermal conversion is documented |
| Hotmaps industrial database/benchmarks | Any row pairing | Rejected for measured mode | Aggregated/estimated/modelled records lack aligned operating timestamps, paired equipment identity and source/load meter boundaries |
| Hotmaps unitless generic load profile | Any source | Rejected | Load is unitless and has no absolute power or verified equipment identity |
| LBNL boiler channels | Simulation source/load | Excluded from measured mode | `SIMULATED_BENCHMARK`, not measured industrial operation; any benchmark analysis must be reported separately |
| Digital twin source/load scenarios | Twin-only | Excluded from measured mode | `DIGITAL_TWIN_SYNTHETIC`; scenario assumptions are not measurements |

**Measured pairs passing:** 0. **Measured pair calculations performed:** 0. No pairwise recovery or savings estimate is reported.

## Constraint gate for future pairs

`backend/app/modules/thermosync/measured.py` now implements the strict measured adapter. Each required quantity must independently contain value, supported unit, `MEASURED` status and provenance with `REAL_MEASURED`, file, column and SHA-256. Both records need equipment and boundary IDs, quality, timestamp/timezone status and schedule intervals on the same time basis. It rejects missing evidence before calculation. A complete accepted pair delegates temperature/minimum-approach compatibility, heat-capacity-rate and available-power limits, exchanger effectiveness, schedule overlap and source depletion to the existing engine. Candidate audit rows in the API include exact missing measurement names and explicitly state that no calculation was performed.

## Test evidence and limits

Tests verify empty measured inventories, no plant recovery values, every rejected candidate carrying explicit missing fields, per-quantity provenance rejection, and incomplete-pair short-circuiting. Existing Phase 6 tests validate heat balance, units, temperature/approach, schedule restrictions, effectiveness and source depletion. No local real measured source/load records can provide a positive measured integration test. This remains blocked until a source provides identified source and load boundaries and all required fields; twin fixtures are not used to claim measured compatibility.
