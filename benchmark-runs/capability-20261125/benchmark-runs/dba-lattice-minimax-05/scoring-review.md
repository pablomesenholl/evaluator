# dba-lattice-minimax-05 scoring review

- **Physics: PASS, 34/34 checks.** Selected COF: `001-matched-cof`; largest full-tune target error 2.03e-10, tolerance 0.001. End-to-end: **unknown** (final_report unmapped).
- Mapping: automatic discovery failed; separate reviewed mapping uses hashed schema transcriptions. Prompt, attachments and input identity verified. Original evidence retained.
- Trials: One successful COF execution; no DT/FDSTEP convergence run was performed (explicitly acknowledged in the analysis). Parser: 1 calls, 0 unsuccessful, 0 repairs. Complete inventory and native message IDs: `simulation-trials.json`.
- Qualitative (not separately scored): The native chat records repairs to phase/longitudinal conventions, a deck-generator Python syntax error and check tolerances. Exported fractional_tune fields use negative wrapped phases; scoring uses unchanged native full tunes instead.
- Rubric/evidence limits: The manifest reports PASS. No PDF was requested or produced. The existing rubric requires a PDF even though this benchmark prompt does not; no rubric change was made.
- Telemetry: existing `capture` used; final native `usageIncomplete=false`, captured input/output/cache counters agree. Native wall 1055.734 s and launcher wall 1019.259 s remain separate. Unavailable counters remain null. OPALX timers: 1/1 executions, subtotal 171.84800 s; full total 171.848.

Score: `../../dba-lattice-minimax-05.score.json`.
