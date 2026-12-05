# dba-lattice-minimax-03 scoring review

- **Verdict:** physics pass (6 primary categories, `dba-lattice-physics-v2`); end-to-end unknown (final_report unmapped, analysis completion unverified).
- Mapping: automatic discovery failed; separate reviewed mapping uses hashed schema transcriptions. Prompt, attachments and input identity verified. Original evidence retained.
- Trials: Three successful COF executions: selected 001 plus separate halved-DT and smaller-FDSTEP checks. No simulation execution failure. Parser: 3 calls, 0 unsuccessful, 0 repairs. Complete inventory and native message IDs: `simulation-trials.json`.
- Qualitative (not separately scored): The native chat records repaired matrix indexing, checker units/array splitting, matching-polish and export-path issues. These are not parser repairs.
- Rubric/evidence limits: No PDF was requested or produced; the selected analysis manifest reports success, an unsupported completion alias in the current rubric. The existing rubric requires a PDF even though this benchmark prompt does not; no rubric change was made.
- Telemetry: existing `capture` used; final native `usageIncomplete=false`, captured input/output/cache counters agree. Native wall 3490.242 s and launcher wall 3503.659 s remain separate. Unavailable counters remain null. OPALX timers: 3/3 executions, subtotal 135.56310 s; full total 135.5631.

Score: `../../dba-lattice-minimax-03.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. Numerical refinements are recorded separately and excluded.

- Physics v3: baseline LD/g consistency is diagnostic; baseline tunes are compared directly. Canonical matrix errors (baseline/matched): 1.841e-10/1.875e-10 (limit 1e-8). Physics remains pass.

- Physics v4: reported matched tunes are diagnostic only; independent matched tunes and native full tunes retain the 1e-3/plane limits. Physics remains pass.
