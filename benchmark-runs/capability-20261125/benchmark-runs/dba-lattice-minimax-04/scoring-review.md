# dba-lattice-minimax-04 scoring review

- **Verdict:** physics pass (6 primary categories, `dba-lattice-physics-v2`); end-to-end unknown (analysis completion unverified).
- Mapping: automatic discovery failed; separate reviewed mapping uses hashed schema transcriptions. Prompt, attachments and input identity verified. Original evidence retained.
- Trials: Two successful COF executions: selected 001 and a halved-DT/FDSTEP check. No simulation execution failure. Parser: 2 calls, 0 unsuccessful, 0 repairs. Complete inventory and native message IDs: `simulation-trials.json`.
- Qualitative (not separately scored): The native chat records repairs to eigenvalue serialization, Twiss signs, momentum-unit conversion and report layout. Final PDF: scientific-reports/build-v9/report.pdf. Report build versions are not simulation trials.
- Rubric/evidence limits: A final PDF exists, but the selected analysis manifest has no status field. The existing rubric requires a PDF even though this benchmark prompt does not; no rubric change was made.
- Telemetry: existing `capture` used; final native `usageIncomplete=false`, captured input/output/cache counters agree. Native wall 2346.470 s and launcher wall 2240.067 s remain separate. Unavailable counters remain null. OPALX timers: 2/2 executions, subtotal 34.74390 s; full total 34.7439.

Score: `../../dba-lattice-minimax-04.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. Numerical refinements are recorded separately and excluded.

- Physics v3: baseline LD/g consistency is diagnostic; baseline tunes are compared directly. Canonical matrix errors (baseline/matched): 1.841e-10/1.874e-10 (limit 1e-8). Physics remains pass.

- Physics v4: reported matched tunes are diagnostic only; independent matched tunes and native full tunes retain the 1e-3/plane limits. Physics remains pass.
