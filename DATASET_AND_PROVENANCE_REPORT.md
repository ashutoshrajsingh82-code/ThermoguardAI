# Dataset and provenance report

Detailed dataset evidence remains in `datasets/audits/`, `datasets/mappings/`, `datasets/docs/acquisition_status.md`, Phase 3 reports and the Phase 4 dictionaries/reports. These source records remain authoritative; this summary does not promote unresolved mappings.

| Dataset | Origin | Local status | Time basis | Variable status | Use in current phases |
|---|---|---|---|---|---|
| Zenodo Industrial Park (`steam_G.xlsx`, `steam_P.xlsx`) | REAL_MEASURED | Audited; 4,332 rows × 24 numbered data columns each | No verified row timestamp | Column meanings and units unresolved | Phase 4 preservation/quality summary only; excluded from physical interpretation and forecasts |
| 2025 boiler completed archive | REAL_MEASURED | Audited; 86,400 rows, 31 columns, 5-second source cadence | Source `date` is naive; timezone not established | Tag names exist but verified meanings/units are insufficient for target interpretation | Separate Phase 4 preprocessing and Phase 5 heuristic candidate screening |
| 2025 boiler uncompleted archive | REAL_MEASURED | Audited; 86,400 rows, 31 columns, 5-second source cadence | Same source time basis; no timezone inferred | Same unresolved mapping limitation | Kept separate from completed variant |
| Phase 2/6/8 twin examples | DIGITAL_TWIN_SYNTHETIC | Deterministic fixtures and model outputs | Model-defined scenario schedules; not plant chronology | Explicitly modeled quantities with assumptions | Demonstrations and sensitivity analysis only |
| Simulated fault/abnormal Phase 10 signals | DIGITAL_TWIN_SYNTHETIC | Deterministic test/demo fixtures | Fixed 5-second synthetic step | Generic signal only, no engineering tag/unit | Candidate logic demonstration and test only |

## Provenance controls

Raw archives are never rewritten by Phase 10. Phase 4 keeps source datasets separate, records source rows and hashes, and flags rather than drops duplicates/outliers. Phase 5 results retain per-variant provenance. Phase 6–8 mark synthetic inputs/results. Phase 9 exposes provenance and limitations in API payloads. Phase 10 writes only `data/processed/phase10/` and includes SHA-256 values for raw files and prior processed directories.

No undocumented column meaning, unit, timezone, demand target, or relationship between a measured signal and a modeled heat source is assumed. The completion of ZIP/workbook ingestion and artifact checks does not make unresolved variables suitable for physical energy calculations.
# Phase 13 canonical integration note

The current evidence-bounded canonical field allowlist, dataset catalogue API, capability matrix and limitations are documented in [datasets/docs/PHASE13_REAL_DATA_INTEGRATION_REPORT.md](datasets/docs/PHASE13_REAL_DATA_INTEGRATION_REPORT.md). OpenML source-described boiler variables and UCI electricity consumption are available as separate read-only series; UCI electricity and OpenML steam output are not promoted to plant thermal demand. All seven dataset groups remain classified by their original provenance. No raw dataset was modified.
