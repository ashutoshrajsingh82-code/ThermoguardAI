# Phase 15.2 visual baseline

This directory is the current reference for future screenshot regression checks. It is not evidence of historical visual preservation.

- Captured: 2026-12-20
- Browser: Google Chrome 158.0.8127.108, headless, driven by Playwright Core
- Desktop viewport: 1440 × 1000 CSS pixels
- Mobile viewport: 390 × 844 CSS pixels
- Capture mode: full-page screenshots; recorded PNG pixel dimensions are listed in `baseline_manifest.json`.
- Source run: the Phase 15.2 real-dashboard browser integration test against the local Vite app and the API started with the project's `.venv`.
- Scope: Overview, SteamGuard, ThermoSync, Forecasting, Optimisation, Data Quality, Copilot and Digital Twin at desktop size; Overview at mobile size.

`baseline_manifest.json` records SHA-256 and exact PNG dimensions. Test-generated screenshots remain separate in `.phase15-validation/screenshots/`.
