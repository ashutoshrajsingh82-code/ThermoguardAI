# Phase 8 — Joint Thermal Energy Optimisation

## Run and outputs

Run from the repository root with the project interpreter:

```powershell
.\.venv\Scripts\python.exe -m backend.app.modules.optimisation.pipeline
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Reports are written to `data/processed/optimisation/`: `optimisation_results.json`, `allocation_schedules.json`, `constraint_validation.json`, `objective_breakdown.json`, `scenario_comparisons.json`, `baseline_comparison.json`, `assumptions_and_provenance.json`, and `solver_status.json`. The Phase 8 pipeline reads Phase 5–7 and Phase 6 outputs as evidence; it does not alter them.

## Solver and mathematical model

The model is a continuous linear transportation problem solved by a deterministic successive-shortest-augmenting-path min-cost-flow implementation using only the Python standard library. This is an exact LP solver for the present bipartite allocation structure and avoids adding a solver dependency. New equipment or cross-period constraints may require a general LP/MIP solver later.

For source `s`, load `l`, and schedule interval `t`, decision variables are:

- `x[s,l,t] >= 0`: compatible recovered heat allocation in kW.
- `e[l,t] >= 0`: external heat supply in kW.
- `u[s,t] >= 0`: unused available recoverable source capacity in kW.
- `z[l,t] >= 0`: unmet load slack, only created when `allow_unmet=True`.

Each active load has `sum_s x[s,l,t] + e[l,t] + z[l,t] = demand[l]`. Source limits require `sum_l x[s,l,t] <= capacity[s]`, with each edge also limited by its ThermoSync recoverable capacity. External supply shares a configured capacity per interval. An edge is omitted if source temperature is below load target plus minimum approach or if source/load schedules do not overlap. Source capacities and edge recoverable capacities are taken after applying the Phase 6 exchanger effectiveness and heat-balance constraints, so the optimizer cannot count gross source duty as delivered heat. Energy reports multiply interval power by duration. The shared source and edge limits prevent double-counting/depletion across loads.

The default objective is `min (1.0 * E_external + 0.0 * E_unused + 1,000,000 * E_unmet)`, where each energy term is kWh and coefficients are dimensionless, so the reported objective is weighted kWh-equivalent. No tariff or value of unused heat was supplied, so its objective coefficient is zero by default; the unused quantity is still calculated and reported. Unmet slack is disabled by default; when enabled its penalty is intentionally much larger than external supply. If the model cannot meet demand without slack, status is `INFEASIBLE` with a per-interval deficit explanation.

The min-cost-flow network represents the unused-heat penalty as a constant source-capacity term minus heat utilized. Stable source/load/edge ordering makes equal-cost allocations deterministic. All constraints are independently checked and reported after solving.

## Phase integration and data gates

- **SteamGuard:** per-variant event counts are included as advisory data. They are unlabelled statistical candidates; no real tag maps to the ThermoSync source. They neither confirm equipment failure nor automatically change source availability.
- **ThermoSync:** its synthetic source/load compatibility and recovery capacities are read from Phase 6. Those capacity values already contain its assumed Cp, minimum outlet, approach, effectiveness, and continuous-schedule assumptions.
- **Forecasting:** Phase 7 reports `INSUFFICIENT_VERIFIED_TARGET`; no forecasts are used. Twin demand snapshots are used only as explicitly labeled synthetic scenario inputs.
- **Digital twin:** baseline, changing-demand, furnace-off, and exchanger-degradation settings supply illustrative scenarios. Synthetic Process A/B demands and modeled steam supply are not real plant measurements.
- **Measured data:** the Phase 6 real-data inventory has `INSUFFICIENT_VERIFIED_MEASUREMENTS`, and Phase 7 has `INSUFFICIENT_VERIFIED_TARGET`. No real industrial optimization result is produced.

## Real-measured solve mode

`POST /api/v1/optimisation/measured` accepts source and load IDs only. It never accepts caller-supplied measurements. IDs resolve against `data/processed/thermosync/measured_inventory.json`, which must have `provenance_label=REAL_MEASURED` and be produced by the verified ThermoSync data path. If the inventory, records, or constraints are absent or invalid, the route returns `INSUFFICIENT_VERIFIED_INPUTS` and `solver_invoked=false`.

Before solving, every requested source/load pair must pass ThermoSync's measured contract: quantity-level provenance, supported units, timestamp/system/boundary and quality evidence, aligned schedules, measured binary source availability, measured load demand, flow/Cp or measured source power, exchanger effectiveness, and verified minimum approach. Only compatible and simultaneously available pairs become solver edges. Engineering constraints include independently provenance-backed external supply capacity and minimum approach. Incompatible or unavailable pairs are excluded and explained in `pair_audit`.

The existing LP applies per-interval source and edge caps, schedules, external capacity, and load balance. The measured adapter then checks per-load energy residuals and source allocation against recoverable source energy over active schedule hours. A failed validation marks the result `VALIDATION_FAILED`. Successful outputs are classified `CALCULATED_ESTIMATE_BASED_ON_MEASURED_INPUTS` and state that they are estimates, not observed recovery or savings. The current measured inventory has no eligible records, so this mode is blocked; the synthetic scenario and what-if routes remain separate.

## Scenario interpretation

The pipeline evaluates no-recovery baseline, recovery enabled, 50% source availability, heat exchanger unavailable, reduced effectiveness 0.35, the twin's increased-demand scenario, and an explicit missing/unreliable-input gate. Successful cases are labeled `DIGITAL_TWIN_SYNTHETIC`. Baseline improvement is a difference between synthetic objective values only; it is not a claim of actual energy or cost savings.

## Limitations

The current LP uses steady power allocations over schedule segments; it does not model thermal storage, ramp rates, nonlinear exchanger curves, pressure/steam quality, equipment startup, network losses, or tariff schedules. Twin load temperatures are proxy targets and Phase 6 uses assumed fluid heat capacity. Before industrial use, verify load demand and supply temperatures, source stream composition/flow/temperatures, exchanger performance, schedules, external supply limits, constraints and costs. Review SteamGuard advisories against instrument mappings and operators before using them as availability information.
