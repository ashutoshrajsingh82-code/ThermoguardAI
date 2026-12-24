# Phase 6 — ThermoSync

## Scope and execution

ThermoSync provides a unit-checked, provenance-aware heat source/load assessment engine in `backend/app/modules/thermosync/`. It does not train models. Rebuild its reports with:

```powershell
.\.venv\Scripts\python.exe -m backend.app.modules.thermosync.pipeline
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Generated files are under `data/processed/thermosync/`: `heat_source_inventory.json`, `heat_load_inventory.json`, `compatibility_matrix.json`, `recovery_potential_report.json`, `scenario_comparison.json`, and `assumptions_and_provenance.json`. The runner reads the checked-in twin JSONL without changing it. Outputs use stable ordering and contain no run-time timestamp.

## Real-data gate

No real source/load potential was calculated. The Zenodo workbooks have no verified numbered-column mappings or units. The 2025 boiler data has unresolved tag meanings and units, and neither source documents an exhaust/source boundary paired with a thermal load, exchanger conditions, and simultaneous schedules. Inventories for real measured sources and loads are therefore empty; reports state `INSUFFICIENT_VERIFIED_MEASUREMENTS` and list the missing evidence. Phase 4 and Phase 5 processed results are not modified or consumed as if their columns were physical variables.

## Calculation and matching

For a flowing source, gross sensible power is `Q = mdot * Cp * (Tin - Tout) / 1000`, yielding kW when flow is kg/s, Cp is J/(kg*K), and temperatures are °C or K. Recoverable power is limited by declared source availability, any direct thermal-power cap, the source outlet floor, the load target plus minimum approach, exchanger effectiveness, and load demand. Temperatures are converted to °C only for compatible C/K inputs. Effectiveness must be a fraction from zero to one; unsupported units raise an error.

Schedules use intervals within an explicitly defined period; unknown schedules do not match. The allocator divides the horizon at schedule boundaries, serves higher-temperature loads first, and depletes a source's remaining temperature/power cap within each interval to avoid double counting. Energy (kWh) is reported separately from peak power (kW). Pairwise standalone compatibility potential is explicitly non-additive.

## Synthetic twin examples

The generated scenarios use the twin's synthetic furnace exhaust and Process A/B outputs only. These are not measured data. The 4,180 J/(kg*K) Cp is a declared water-like twin proxy and is not validated for exhaust gas; twin load temperatures stand in as assumed targets; minimum approach is assumed to be 15 K; the outlet floor is assumed to be 180 °C; effectiveness comes from a configured twin setting; and continuous 24-hour schedules are assumed. Results are therefore illustrative calculations, not engineering recommendations or verified plant savings. The scenario set includes no recovery, each load independently, combined cascade allocation, source unavailable, reduced effectiveness (0.35), and non-overlapping schedules.

The twin baseline's `energy_balance.recovered_heat_kw` is zero because its existing steam allocation fills Process B demand. ThermoSync reports separate *potential to displace modeled load* under the explicit scenario assumptions; it does not overwrite or claim actual recovery.

## Outstanding evidence

For an industrial estimate, obtain verified source identity/boundary, source inlet/outlet temperatures, mass or volumetric flow with conversion basis, fluid composition or justified Cp, load supply/return temperatures and power, aligned operating schedules and timezone metadata, exchanger effectiveness or UA/flow model, approach-temperature design basis, and documented connection/availability constraints. Establish measurement uncertainty and validate calculated energy against independent meters before operational use.
