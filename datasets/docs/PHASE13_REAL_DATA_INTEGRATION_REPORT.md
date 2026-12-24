# Phase 13 — Real Dataset Integration and Capability Validation

**Status: implemented with evidence-bounded scope.** Verified source fields are available through read-only APIs. Physical steam-loss, measured waste-heat recovery, industrial demand forecasting and real optimization remain blocked where source measurements, units, boundaries or mappings are incomplete. No synthetic values are used as a fallback for missing real data.

## Dataset evidence and canonical integration

The catalogue reports all seven audited dataset groups from the local audit inventory and includes actually present source paths, file sizes, recorded hashes, table schemas, quality summaries, provenance classes and field-mapping status. The canonical series allowlist is in `datasets/mappings/canonical_real_fields.json` and contains only source-supported fields:

| Dataset | Canonical fields served | Timestamp/cadence | Meaning and units | Use boundary |
|---|---|---|---|---|
| OpenML 41170 boiler | `water_input_flow`, `water_input_temperature`, `water_input_pressure`, `steam_output_flow`, `steam_output_temperature`, `steam_output_pressure` | Parsed `date_time`; sorted chronologically; 60 seconds; timezone unknown | Source feature labels identify WaterInput/SteamOutput. Exact unit notation is retained: ton/h with ton basis unresolved; °C; kg/cm2 with gauge/absolute basis unresolved. No conversions. | Source-described measured boiler data. `SteamOutput` is not established as plant thermal demand. `X` remains unmapped and entirely missing. |
| UCI steel electricity | `electricity_energy_consumption` (`Usage_kWh`) | Parsed `date`; sorted chronologically; 900 seconds; timezone unknown | Industrial electricity consumption, kWh. | Electrical energy only; not a steam or thermal demand signal. |

The OpenML CSV raw SHA-256 is `71498c6654e99eecddae75ab08d7670c15411c03c95c021f4d3646ab20259d05`; it has 44,643 rows. The UCI CSV raw SHA-256 is `9b1cee6f9cb9cd9df2b95814ca90a9a2ff15b7f5f1fba0fae3c643e82072eacc`; it has 35,040 rows. The adapter rechecks the relevant raw file SHA-256 before every series read. It retains source column, original timestamp, source row number, provenance label, missing-value status and transformation history. Paging is stable and chronological. No raw files are written.

Scientific Data boiler variants, Zenodo workbooks, LBNL benchmark signals, Hotmaps resources and SLIDe examples remain catalogued with their existing evidence classes. They are not promoted to canonical series where local physical-column mappings or time series semantics are unresolved. The two Scientific Data variants remain separate.

## Capability matrix

`datasets/audits/feature_capability_matrix.json` documents requirements and status for 11 capabilities, including required measurement meanings, units, cadence, labels, current source support and missing requirements.

- Generic anomaly and sensor-quality candidate screening: **PARTIALLY_SUPPORTED**. Scientific Data histories can support generic statistical screening, but local tag alignment/units and real fault labels are unresolved; results are not confirmed faults.
- Steam leakage assessment: **INSUFFICIENT_DATA**. No verified complete common-boundary flow balance and loss terms.
- Steam-trap fault classification: **NOT_AVAILABLE**. No trap-specific measurements, identifiers or verified labels.
- Boiler/plant demand forecast: **INSUFFICIENT_DATA / `INSUFFICIENT_VERIFIED_TARGET`**. OpenML steam output is not established as plant demand; UCI is electrical consumption; Scientific Data local target mapping and units are unresolved. Prediction outputs remain empty.
- Waste-heat availability: **PARTIALLY_SUPPORTED** as contextual/benchmark information only. There is no site-specific measured availability series.
- Heat exchanger compatibility, heat recovery and joint optimization: **SIMULATED_DATA_ONLY**. Existing Phase 6/8 outputs remain synthetic twin scenarios.
- Financial savings: **INSUFFICIENT_DATA**. Verified industrial baseline, intervention period and tariff/currency basis are absent.
- Copilot explanations: **PARTIALLY_SUPPORTED**, based on local reports and the current capability matrix. Synthetic what-if analysis retains its explicit label.

These states communicate evidence limits, not performance metrics.

## Backend and dashboard changes

New read-only endpoints:

- `GET /api/v1/data-integration/datasets` — dataset files, inventory, schema, source hashes, provenance, mapping status and limitations.
- `GET /api/v1/data-integration/capabilities` — evidence-bounded feature matrix.
- `GET /api/v1/data-integration/datasets/{dataset_id}/series/{field_name}?offset=0&limit=500` — source-verified chronological records; `limit` is 1–1000.

Unknown datasets return 404; unverified field requests return 409 without a fallback; schema/checksum failures return 409; invalid pagination returns 422. The existing `/api/v1/data-quality` response now uses the current audited catalog and feature matrix. The existing Data Quality page presents those values through its existing components and class names. No CSS, layout, palette or component placement was changed. The Copilot can answer capability-status questions from the matrix and report its evidence source.

Detailed route contracts are in [API_DOCUMENTATION.md](../../API_DOCUMENTATION.md). Architecture is described in [SYSTEM_ARCHITECTURE.md](../../SYSTEM_ARCHITECTURE.md).

## Tests and integrity validation

Using `.venv\Scripts\python.exe`:

- Full backend suite: **70 passed**, including new adapter, API schema/status, provenance, unmapped-field rejection and Copilot capability grounding tests.
- Frontend `npm test`: **3 passed**.
- Frontend `npm run build`: **passed** (`tsc -b` and Vite production build). Initial JS bundle 264.07 kB; deferred charts chunk 449.23 kB, unchanged code-splitting arrangement.
- OpenML and UCI canonical field series tests confirmed row counts, chronological first rows, cadences, source unit preservation and unchanged source hashes.
- Phase 10's recorded `preserved_sha256` set: **124/124 match** after restoring the known Phase 7 test-generated `data_suitability_assessment.json` from `.phase12_tmp/pre_phase12_processed/` to its protected Phase 10 hash. No Phase 4–10 artifact is intentionally regenerated by Phase 13.

## Changed files

- Added canonical source allowlist, capability matrix, integration service/router and tests.
- Updated backend router registration and the existing Data Quality API data source.
- Updated the existing Data Quality component to consume the enriched report data; no style file or layout markup was changed.
- Updated Copilot retrieval for capability-status questions.
- Updated dataset/API/architecture/README documentation and this report.

## Remaining limitations

- Source times have no verified timezone; the API returns naive parsed timestamps and does not localize them.
- OpenML unit strings preserve source notation only; ton basis and pressure basis are unresolved. No conversion is offered.
- Current UCI support is electricity consumption, not thermal demand.
- No verified demand target, complete steam mass-balance boundary, real waste-heat source/load pair, schedules, exchanger measurements, verified plant fault labels, tariffs or live connection exists.
- Catalog values and reports are static local files. This is not real-time monitoring and is not an equipment-control interface.
- The catalog checksum describes the last audit; selected canonical source reads additionally verify their expected SHA-256 at request time.
