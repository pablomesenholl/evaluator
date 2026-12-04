# dba-cof-codex-02

- **Verdict:** physics pass (6 primary categories, `dba-cof-physics-v2`); end-to-end success (workflow, physics and required delivery verified).
- **Selection/mapping:** nominal `005-nominal-step-check`, displaced `002-displaced` from the agent's final study/report. Automatic mapping failed; labelled manual draft and separate `artifacts.reviewed.json` retained. Hashed adapters copy native data and the agent's same-orbit claim; no reference values inserted. Prompt, raw results, frame and input identity verified.
- **Parser/trials:** 6 parser calls, 0 failures/repairs; 6 COF executions (all process-successful/converged), all timed, OPALX sum 562.3032 s. Intermediate nonstable maps are numerical outcomes, not parser failures. Full inventory: `simulation-trials.json`.
- **Qualitative:** Six converged COF executions: three NON_UNIT_CIRCLE and three STABLE. The agent selected nominal 005 and displaced 002 explicitly in its manifest/report. Smaller FDSTEP did not remove the warning; changing nominal DT from 0.8 to 4 ps and increasing FDSTEP restored STABLE. All six trials and timers count. The selected seeds use different numerical settings; this is not a uniform DT-convergence study. Final PDF: build-v3.
- **Telemetry:** existing native capture; counters match final runner output. Native/launcher wall 604.690/611.487 s retained separately. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-cof-codex-02.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. Numerical refinements are recorded separately and excluded.
