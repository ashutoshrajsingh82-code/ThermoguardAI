# ThermoGuard AI — Stabilization Changes

## Fixed

- **STAB-01: backend requirements drift.** The root `requirements.txt` now has the same pinned backend packages as `backend/requirements.txt`, including `psycopg[binary]`. A regression test checks those pins and confirms that tests use the repository `.venv` interpreter. The installed environment reports no broken requirements.
- **Backend launch ambiguity.** The documented repository-root command explicitly uses `.venv\Scripts\python.exe` and `--app-dir backend`; it was exercised successfully. This resolves the import-path issue without changing package layout or application code.

## Preserved

- No raw datasets, Phase 4–10 outputs, frontend source/design, or database configuration were changed.
- No Phase pipeline or report generator was run. Test execution did not regenerate Phase artifacts.
- No real industrial capability or data availability is claimed by this stabilization work.

See [PROJECT_STABILITY_AUDIT.md](PROJECT_STABILITY_AUDIT.md) for the full evidence and unresolved issues.
