# dba-cof-codex-01

- **Verdict:** physics fail, 24/27 checks pass; end-to-end failed (physics tolerance exceeded). Runner exited normally.
- **Failed checks:** `displaced_residual_px` = +5.37238e-07 p/(mc) (strict absolute limit 1e-07); `displaced_residual_py` = -2.96678e-07 p/(mc) (strict absolute limit 1e-07); `seed_difference_py` = +3.58396e-07 p/(mc) (strict absolute limit 1e-07).
- **Selection/mapping:** nominal `001-nominal`, displaced `002-displaced` from the agent's final study/report. Automatic mapping failed; labelled manual draft and separate `artifacts.reviewed.json` retained. Hashed adapters copy native data and the agent's same-orbit claim; no reference values inserted. Prompt, raw results, frame and input identity verified.
- **Parser/trials:** 2 parser calls, 0 failures/repairs; 2 COF executions (all process-successful/converged), all timed, OPALX sum 111.4332 s. Intermediate nonstable maps are numerical outcomes, not parser failures. Full inventory: `simulation-trials.json`.
- **Qualitative:** Both native solves converged and were STABLE, but PTOL=5e-6 was looser than the frozen 1e-7 evaluator bound. The displaced px/py return residuals and vertical momentum difference between seeds fail. The agent accepted them under its own tolerances and performed no numerical refinement; accurate tunes/maps do not resolve these closure failures. A final PDF exists.
- **Telemetry:** existing native capture; counters match final runner output. Native/launcher wall 352.425/359.222 s retained separately. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-cof-codex-01.score.json`. Frozen scoring rules unchanged.
