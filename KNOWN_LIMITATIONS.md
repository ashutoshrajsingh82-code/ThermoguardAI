# Known limitations

- No verified live plant connection, industrial control path, operator alarm workflow, or real-time monitoring exists.
- The 2025 boiler tag meanings/units are not sufficiently verified for physical steam-loss calculations, source/load matching, or a thermal-demand target. Completed and uncompleted data stay separate.
- Zenodo workbook columns are numbered/unmapped, and no usable row timestamps were identified; these data are not assigned physical meaning or units.
- Therefore real forecasting is blocked (`INSUFFICIENT_VERIFIED_TARGET`); no forecast accuracy is claimed.
- ThermoSync lacks a verified measured source/load pair with compatible temperature, flow/capacity, unit, schedule and boundary evidence. Physical recovery potential is unavailable from measured datasets.
- Phase 8 optimization and overview reduction figures use digital-twin synthetic inputs only. They are not verified industrial energy or cost savings.
- SteamGuard anomaly/fault outputs are heuristics. No labeled fault benchmark or verified map to equipment exists; precision/recall/F1 are not reported.
- Copilot is deterministic local report/document retrieval, not a general-purpose generative assistant. It is limited to local sources and explicit synthetic optimizer what-ifs; unsupported facts remain unresolved.
- APIs read static artifacts. Freshness is file/artifact freshness rather than sensor freshness. The existing digital twin can simulate software state but is not plant telemetry.
- Browser dashboard load time and process memory are environment-dependent; Phase 10 records frontend bundle/build sizes and backend timings, and marks unavailable measurements as not measured.
- Recharts is lazy-loaded; in the measured production build, the initial JavaScript bundle is approximately 264 KB and the deferred charts chunk approximately 449 KB (uncompressed).
- This project has not undergone operational safety, cybersecurity, high-availability, load, or production deployment validation.
- Phase 17 container runtime, PostgreSQL migration/recovery, and fresh Chrome checks remain unverified because the managed validation environment cannot access Docker Engine or local TCP sockets. Compose syntax and static build/configuration checks do not establish deployment readiness. See `datasets/docs/PHASE17_DEPLOYMENT_READINESS_REPORT.md`.
- Phase 14 source-specific forecasts cover OpenML boiler output flow and UCI electrical consumption only; neither is plant thermal demand. The source ton basis in OpenML remains unresolved. The LBNL classifier is evaluated only on simulated hot-water scenarios with limited whole-file holdouts. No trained real-plant fault detector or steam-trap classifier is available.
