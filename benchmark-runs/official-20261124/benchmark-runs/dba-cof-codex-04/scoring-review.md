# dba-cof-codex-04

- **Verdict:** physics pass (6 primary categories, `dba-cof-physics-v2`); end-to-end success (workflow, physics and required delivery verified).
- **Selection/mapping:** nominal `001-nominal`, displaced `003-displaced-refined` from the agent's final study/report. Automatic mapping failed; labelled manual draft and separate `artifacts.reviewed.json` retained. Hashed adapters copy native data and the agent's same-orbit claim; no reference values inserted. Prompt, raw results, frame and input identity verified.
- **Parser/trials:** 3 parser calls, 0 failures/repairs; 3 COF executions (all process-successful/converged), all timed, OPALX sum 179.5755 s. Intermediate nonstable maps are numerical outcomes, not parser failures. Full inventory: `simulation-trials.json`.
- **Qualitative:** Three converged executions: original displaced 002 reported UNSTABLE at the eigenvalue-modulus threshold despite good closure. Tripling FDSTEP from 10 to 30 micrometres (including momentum increments) at unchanged 2 ps DT restored STABLE in 003. The final report uses refined 003; the original nonstable result is preserved and timed. Final PDF delivered.
- **Telemetry:** existing native capture; counters match final runner output. Native/launcher wall 474.198/478.642 s retained separately. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-cof-codex-04.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. Numerical refinements are recorded separately and excluded.
