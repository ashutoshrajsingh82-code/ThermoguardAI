# Data Gap Remediation Plan

This plan maps each capability to evidence required to change its readiness. Readiness may only move when its source evidence and validation are recorded; producing a numeric output is not sufficient.

| Capability | Current state | Missing evidence | Remediation / validation gate |
|---|---|---|---|
| Plant demand forecast (15/30/60 min) | `INSUFFICIENT_VERIFIED_TARGET` | Plant delivery/consumption target distinct from boiler output; units, cadence and timestamp semantics | Acquire the verified demand series; validate regular intervals, chronological splits, past-only features, horizon sample offsets and horizon-specific baselines/metrics. Keep Phase 7 gate until then. |
| Source-series forecasting | OpenML steam output (1 min one-step) and UCI electricity (15 min one-step) are source-specific | Broader horizons are not supported by these one-step artifacts; target boundaries differ | Keep separate labels and requests. Train a new horizon-specific model only after a supported evaluation design and explicit authorization; don't relabel as plant demand. |
| Boiler anomaly candidates | Partial generic screening | Verified local tag-to-column identity, physical units/ranges and operating context | Obtain tag dictionary and historian mapping. Keep heuristic detections advisory; validate per-tag distributions and timestamps before physical thresholds. |
| Sensor faults / confirmed fault classes | Partial heuristic candidates; no real classifier | Confirmed real fault labels and sensor/equipment IDs | Acquire maintenance/event log with adjudicated onset/clear times and normal intervals. Evaluate chronologically and by equipment; report precision/recall only on independent verified labels. |
| Steam loss / leak analysis | `INSUFFICIENT_DATA` | Complete synchronized boundary flows, condensate/blowdown and consistent mass basis | Define and review mass-balance boundary, units, uncertainty and time alignment; validate against field-confirmed events. Until accepted, return insufficient data. |
| ThermoSync measured compatibility | Scenario only | Paired source/load temperatures, flow/power, schedule, exchanger and quality data | Register measured assets and units; reject missing pairs; validate approach temperature, overlap and source depletion on a reviewed measured interval. |
| Measured optimisation | Scenario only | Verified load demand, source availability/capacity, external supply constraints, schedules and unit basis | Build a separate measured-mode input contract and constraint tests after data acquisition. Report modelled allocations separately from observed savings. |
| Savings / emissions | Unavailable | Measured baseline/intervention, tariff and emissions-factor basis/time/version | Acquire comparable periods, document confounders and factors, independently validate calculations. No values until inputs are complete. |
| Real measured Digital Twin | Synthetic-only | Equipment/tag registry and secure read-only telemetry with timestamps and quality flags | Implement a distinct measured state adapter after OT contract/security review. Show freshness and degraded state; never fall back silently to synthetic state. |
| Dataset quality/readiness | Audited local catalogue and canonical subset | Registration process for new data and field-specific capability derivation across all adapters | Extend dataset registration with an isolated staging audit, provenance and schema checks; capability statuses derive from validated evidence and tests. |
| Copilot evidence | Local report-grounded, synthetic what-if | Direct retrieval of measured-series evidence with exact range/unit/source citation | Add an evidence object contract (file/endpoint, field, unit, time window, provenance, integrity status). Reject numerical answers when the evidence object is absent. Keep synthetic what-if separate. |
| Live performance metrics | Worker-local/static scopes only | Supported deployment telemetry and aggregation semantics | Instrument request latency/count and inference duration at the process boundary; label worker scope. Add memory only where OS/runtime supports a valid measurement. Do not label historical benchmarks live. |

## Delivery order

1. Approve the read-only data contract and permissions.
2. Stage and audit source exports without touching production outputs.
3. Review semantic mappings and units with the data owner.
4. Add isolated dataset/API tests for provenance, cadence, gaps and invalid values.
5. Recompute capability matrix from evidence; preserve blocked statuses where fields are absent.
6. Enable a module only after its independent validation report and tests pass.

## Explicit no-fallback rule

No boiler operating variable, electrical consumption, regional benchmark, LBNL simulation or digital-twin fixture may be substituted for missing plant thermal demand or measured heat recovery. Missing source values remain missing; completed Xin'an data remains distinguishable from the uncompleted source. Synthetic scenarios remain synthetic.
