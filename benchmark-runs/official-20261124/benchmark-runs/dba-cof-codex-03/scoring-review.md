# dba-cof-codex-03

- **Verdict:** physics pass (6 primary categories, `dba-cof-physics-v2`); end-to-end unknown (final_report unmapped).
- **Closure revision:** formerly failed the component-wise normalized-momentum criterion. The dimensionless slope residual is 8.06931e-09 and seed agreement 8.84656e-09; both pass the prescribed strict 1e-7 limit. Independent calibration, not these runs, validated attainability.
- **Selection/mapping:** nominal `001-nominal`, displaced `002-displaced` from the agent's final study/report. Automatic mapping failed; labelled manual draft and separate `artifacts.reviewed.json` retained. Hashed adapters copy native data and the agent's same-orbit claim; no reference values inserted. Prompt, raw results, frame and input identity verified.
- **Parser/trials:** 2 parser calls, 0 failures/repairs; 2 COF executions (all process-successful/converged), all timed, OPALX sum 89.2839 s. Intermediate nonstable maps are numerical outcomes, not parser failures. Full inventory: `simulation-trials.json`.
- **Qualitative:** Both native solves converged and were STABLE. The agent used PTOL=5e-6 and made no numerical refinement; measured position/angular closure satisfies the revised coordinate-consistent criterion. No PDF was produced, so end-to-end success remains unknown.
- **Telemetry:** existing native capture; counters match final runner output. Native/launcher wall 220.954/227.582 s retained separately. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-cof-codex-03.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. No numerical refinement study observed.
