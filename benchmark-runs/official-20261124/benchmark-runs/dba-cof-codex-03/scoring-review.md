# dba-cof-codex-03

- **Verdict:** physics fail, 24/27 checks pass; end-to-end failed (physics tolerance exceeded). Runner exited normally.
- **Failed checks:** `displaced_residual_px` = +5.37167e-07 p/(mc) (strict absolute limit 1e-07); `displaced_residual_py` = -2.96604e-07 p/(mc) (strict absolute limit 1e-07); `seed_difference_py` = +3.58302e-07 p/(mc) (strict absolute limit 1e-07).
- **Selection/mapping:** nominal `001-nominal`, displaced `002-displaced` from the agent's final study/report. Automatic mapping failed; labelled manual draft and separate `artifacts.reviewed.json` retained. Hashed adapters copy native data and the agent's same-orbit claim; no reference values inserted. Prompt, raw results, frame and input identity verified.
- **Parser/trials:** 2 parser calls, 0 failures/repairs; 2 COF executions (all process-successful/converged), all timed, OPALX sum 89.2839 s. Intermediate nonstable maps are numerical outcomes, not parser failures. Full inventory: `simulation-trials.json`.
- **Qualitative:** Same failure mechanism as 01: PTOL=5e-6 permits residuals above the frozen 1e-7 bound. The displaced px/py return residuals and vertical momentum difference between seeds fail despite both native results being converged/STABLE. No retry was made because the agent accepted the looser tolerance. No PDF was produced; the physics failures already determine end-to-end failure.
- **Telemetry:** existing native capture; counters match final runner output. Native/launcher wall 220.954/227.582 s retained separately. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-cof-codex-03.score.json`. Frozen scoring rules unchanged.
