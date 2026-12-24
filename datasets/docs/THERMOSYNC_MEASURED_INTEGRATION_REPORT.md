# ThermoSync Measured Integration Report

## Implementation status

The ThermoSync page now opens in **Measured data** mode. Its inventory uses the measured-readiness API contract and contains only records accepted by the strict measured adapter. Current verified inventories are empty. The synthetic heat source, heat load, compatibility, and recovery panels remain available under **Illustrative twin scenarios**, which is an explicit separate mode and remains tagged `DIGITAL_TWIN_SYNTHETIC`.

The measured endpoint reports plant recovery power and energy as unavailable and states that no calculation was performed. It does not read values from synthetic Phase 6 artifacts to populate measured fields.

## Quantity provenance and validation

Each required thermal quantity must independently provide a finite value, supported unit, `MEASURED` status, and provenance containing `REAL_MEASURED`, source file, source column, and source SHA-256. A complete pair must also provide equipment and boundary identity, quality status, timestamps, timezone status, verified clock alignment, and schedule intervals on the same timestamp basis. The approach temperature requires separate verified engineering provenance.

The measured adapter rejects incomplete inputs before calculation. If complete measured records become available, it delegates validated temperature/minimum-approach checks, schedule overlap, heat-capacity-rate and thermal-power limits, exchanger effectiveness, and source depletion to the Phase 6 engine. Incomplete/unknown units, identities, provenance, timestamps, or schedules do not yield a recovery estimate.

## Rejected local candidates

The API `GET /api/v1/thermosync/measured-readiness` returns these audited candidate categories and their field-level missing evidence:

| Candidate | Result | Missing or incompatible evidence |
|---|---|---|
| OpenML WaterInput → SteamOutput | Rejected | Verified source and load boundaries/identities, source outlet temperature, resolved flow unit plus specific heat or measured source kW, verified load kW demand, effectiveness, approach, overlapping schedules, timestamp timezone/clock alignment, and measurement quality. Boiler steam output is not established as plant demand. |
| OpenML boiler → UCI `Usage_kWh` | Rejected | Shared plant identity and thermal load boundary; thermal kW and required/minimum temperatures; documented electricity-to-thermal conversion; source flow/Cp or power; source outlet temperature; exchanger effectiveness and approach; aligned schedules/clocks and quality. No conversion is applied. |
| Zenodo numbered columns | Rejected | Authoritative tag meanings, validated units, equipment/boundary identities, timestamps/timezone and clock alignment, source inlet/outlet, flow/Cp or power, load power/temperatures, exchanger data, schedules, quality. |
| 2025 boiler tag columns | Rejected | Authoritative tag mappings and units, equipment/boundary identities, source inlet/outlet, flow/Cp or power, load power/temperatures, exchanger data, schedule/timezone/clock alignment and quality. Completed and uncompleted variants remain separate. |

All rows have `calculation_performed=false` and null recovery values. Benchmark, aggregated, simulated, and synthetic candidates are not mixed into these measured pairings.

## Files changed

- `backend/app/modules/thermosync/measured.py` — strict quantity provenance/evidence gate and measured inventory audit.
- `backend/app/api/phase9.py` — measured-readiness response now exposes empty measured inventories, rejected candidates, exact missing fields, and null plant recovery potential.
- `frontend/src/App.tsx` — measured mode is the default; existing twin scenario inspection is retained behind a separate mode selector.
- `frontend/tests/dashboard.e2e.mjs` — interaction assertions updated for the default measured mode and explicit illustrative mode.
- `tests/test_measured_thermosync_readiness.py` — empty inventory, no-calculation, candidate audit, incomplete evidence and independent provenance checks.
- `datasets/docs/THERMOSYNC_MEASURED_COMPATIBILITY_REPORT.md` — updated gates and evidence status.

No raw or processed dataset was modified. No CSS or dashboard layout files were changed.

## Validation

- `.venv\Scripts\python.exe -m pytest tests/test_measured_thermosync_readiness.py tests/test_thermosync.py -q`: **10 passed**.
- Frontend `npm test`: **8 passed**.
- Frontend `npm run build`: **passed**.
- An expanded run including `tests/test_api_phase9.py` stalled after the initial direct tests when it entered the existing TestClient integration path. The run was interrupted; it is not reported as passing. This is consistent with the repository's previously documented local TestClient stall.
- Browser interaction verification was not run: local socket access to `127.0.0.1:5174` and `127.0.0.1:8000` was denied by the managed environment. The E2E assertions were updated, but browser behavior is not claimed as verified here.

## Remaining data limitation

There is no local complete, verified, measured source/load pair. Therefore a real measured pair cannot pass end-to-end against actual dataset rows yet. A positive measured calculation and actual plant recovery potential remain blocked pending source/load identity, validated physical fields and units, schedules/time alignment, and exchanger evidence. Synthetic twin values are not used to bridge this gap.
