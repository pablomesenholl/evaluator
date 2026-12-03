# dba-lattice-minimax-01 scoring review

- **Physics: PASS, 34/34 checks.** Selected COF: `002-matched-cof`; largest full-tune target error 5.15e-10, tolerance 0.001. End-to-end: **unknown** (final_report unmapped, analysis completion unverified).
- Mapping: automatic discovery failed; separate reviewed mapping uses hashed schema transcriptions. Prompt, attachments and input identity verified. Original evidence retained.
- Trials: Three successful COF executions: auxiliary baseline, selected matched 002, and a matched DT/FDSTEP convergence check. No simulation execution failure. Parser: 3 calls, 0 unsuccessful, 0 repairs. Complete inventory and native message IDs: `simulation-trials.json`.
- Qualitative (not separately scored): The native chat records repaired model-script issues (function name, optimizer shape and dispersion cross-check) plus an analysis-path error. These are not parser repairs.
- Rubric/evidence limits: No PDF was requested or produced; the analysis manifest has no status field. The existing rubric requires a PDF even though this benchmark prompt does not; no rubric change was made.
- Telemetry: existing `capture` used; final native `usageIncomplete=false`, captured input/output/cache counters agree. Native wall 1695.175 s and launcher wall 1721.879 s remain separate. Unavailable counters remain null. OPALX timers: 3/3 executions, subtotal 34.13057 s; full total 34.13057.

Score: `../../dba-lattice-minimax-01.score.json`.
