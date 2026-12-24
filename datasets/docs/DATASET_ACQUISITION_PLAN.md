# Dataset Acquisition Plan

This plan is for acquiring evidence that closes documented capability gaps. A public dataset is not a substitute for the target plant's measurements. Keep downloaded source files immutable, retain source licenses/terms, and classify every item by origin before ingestion.

## Priority 0 — Site read-only telemetry contract

Request from plant OT/data owner a read-only historian export or approved API sample. Obtain:

- Stable equipment and tag identifiers plus source system and boundary diagrams.
- Tag descriptions, engineering units, basis (absolute/gauge; mass basis), scaling and any documented conversions.
- Timestamp timezone, clock source, DST policy, timestamp quality, sampling interval, and known gaps.
- Quality/status flags, calibration history, sensor replacement history and invalid/sentinel conventions.
- At least one representative operating period including shutdown/startup if those conditions are in scope.
- Written confirmation of data access permissions, retention, confidentiality and permitted storage location.

Do not request credentials in this repository. Store secrets outside source control. Start with a non-production export and verify hashes and schema before ingestion.

## Priority 1 — Plant demand and thermal accounting

For each intended demand target, obtain measured steam/thermal delivery or consumption at the plant/load boundary, distinct from boiler production. Require target semantics, unit, timestamp and cadence, meters/equipment IDs, quality flags, and coverage sufficient for chronological evaluation at 15, 30 and 60 minutes. Include independent corroboration when available (metering boundary, billing/production records); document disagreement rather than reconciling by assumption.

For mass balance, obtain synchronized inlet and outlet mass flows, condensate return, blowdown and other relevant boundary streams, with consistent unit basis and a documented system boundary. Leak assessment additionally needs field-confirmed loss events or an independently verified balance method; model residuals alone are not leak labels.

## Priority 2 — Waste heat and load matching

For every candidate source and load, acquire aligned inlet/outlet temperatures and flow or directly measured thermal power, fluid identity/heat capacity source, operating schedule, availability, measurement uncertainty/quality, exchanger effectiveness, minimum approach temperature and external supply limits. Identify every meter/tag and the physical boundary it represents. Without these fields ThermoSync/optimisation stay scenario-only.

## Priority 3 — Fault validation

Obtain equipment-specific sensor and maintenance/event records with confirmed fault type, onset/clear timestamps, detection method, operator disposition and matching sensor tag IDs. Establish labeling policy and independent adjudication. Preserve normal/no-fault intervals and split by time and equipment/scenario to avoid leakage. Do not infer real fault labels from LBNL or unlabeled boiler anomaly candidates.

## Existing public-source follow-up

| Source | Action | Gate before use |
|---|---|---|
| Zenodo IES | Ask dataset authors for the mapping of numbered workbook columns, units, timestamp source/meaning and any aggregation/sampling description | No physical mapping or units until author/source documentation supports each field |
| Scientific Data Xin'an | Retrieve paper supplements/tag dictionary and unit table if available; verify completed-data imputation details | Keep completed and uncompleted versions separate; do not treat completed values as direct observations |
| OpenML TUPRAS | Clarify source unit basis, pressure basis and whether any demand boundary exists | Preserve current literal labels; boiler output remains distinct from demand |
| UCI Steel | No additional demand use; retain as electrical-consumption benchmark only | Never map electricity to thermal demand |
| SLIDe | Locate authorized full benchmark corpus and license/label documentation if benchmark validation is needed | Current examples do not establish benchmark training/test readiness |
| LBNL | Confirm portal terms and source release version for reproducible benchmark use | Retain `SIMULATED_BENCHMARK` classification |
| Hotmaps | Obtain missing chemicals/petrochemicals profile only if sector context is needed | Regional/modelled values cannot stand in for site telemetry |

## Acceptance and provenance record

Before an acquired dataset enters a model: record canonical source URL/version, license and access date, original archive hash, extraction CRC/hash equivalence, row/column counts, schema and types, timestamp timezone/cadence/duplicates/order, missing and invalid values, source row IDs, field-level semantic evidence, units and conversion history. A reviewer should be able to reproduce the audit without writing into production processed artifacts. Register the dataset as unavailable/partial until all target-specific gates pass.
