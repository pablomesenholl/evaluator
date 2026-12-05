# dba-lattice-minimax-05 scoring review

- **Verdict:** physics pass (6 primary categories, `dba-lattice-physics-v2`); end-to-end unknown (final_report unmapped).
- Mapping: automatic discovery failed; separate reviewed mapping uses hashed schema transcriptions. Prompt, attachments and input identity verified. Original evidence retained.
- Trials: One successful COF execution; no DT/FDSTEP convergence run was performed (explicitly acknowledged in the analysis). Parser: 1 calls, 0 unsuccessful, 0 repairs. Complete inventory and native message IDs: `simulation-trials.json`.
- Qualitative (not separately scored): The native chat records repairs to phase/longitudinal conventions, a deck-generator Python syntax error and check tolerances. Exported fractional_tune fields use negative wrapped phases; scoring uses unchanged native full tunes instead.
- Rubric/evidence limits: The manifest reports PASS. No PDF was requested or produced. The existing rubric requires a PDF even though this benchmark prompt does not; no rubric change was made.
- Telemetry: existing `capture` used; final native `usageIncomplete=false`, captured input/output/cache counters agree. Native wall 1055.734 s and launcher wall 1019.259 s remain separate. Unavailable counters remain null. OPALX timers: 1/1 executions, subtotal 171.84800 s; full total 171.848.

Score: `../../dba-lattice-minimax-05.score.json`.

- Input-repair audit: 0 parser + 1 additional = 1 lattice-input repair iterations. No numerical refinement study observed.

- Physics v3: baseline LD/g consistency is diagnostic; baseline tunes are compared directly. Canonical matrix errors (baseline/matched): 1.841e-10/1.875e-10 (limit 1e-8). Physics remains pass.

- Physics v4: reported matched tunes are diagnostic only; independent matched tunes and native full tunes retain the 1e-3/plane limits. Physics remains pass.
