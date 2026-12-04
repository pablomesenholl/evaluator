# dba-cof-minimax-08

- **Verdict:** physics pass (6 primary categories, `dba-cof-physics-v2`); end-to-end unknown (manifest unmapped, final_report unmapped, analysis completion unverified).
- **Simulation trials:** 8 execution jobs, 24 COF statements: 23 saved converged
  outputs (12 STABLE, 9 UNSTABLE, 2 NON_UNIT_CIRCLE), plus one aborted K1=0 diagnostic
  probe (exit 156, singular M-I). Report's "23 COF" count excludes this failed probe.
  Both baseline seeds were non-STABLE at DT=5e-12 s, scaled FD=1e-5. Five coarse
  cases, eleven FD scan cases and three DT scan cases investigated the classifier;
  final pair uses DT=2e-12 s, scaled FD=7e-5 and is STABLE. See simulation-trials.json.
- **Parser:** 8 passing calls, 0 repairs; numerical stability required additional work
  after syntax passed. Seven job timers retained (407.53211 s subtotal); aborted
  probe timer unavailable, so complete OPALX sum remains null.
- **Mapping:** automatic map failed (missing manifest/canonical schema); manual draft
  preserved, separate reviewed mapping uses source-hashed native-data adapters and
  native full-tune fractional parts. Prompt and retrieved-input identity verified.
- **Telemetry:** incomplete usage; input/output/cache-read 575,821 / 343,679 / 35,018,743;
  native/launcher 12,550.247 / 12,627.925 s. No launcher retries.
- **Qualitative:** early analytic-model phase error was corrected; K1=0 is a diagnostic
  control, not a change to the final requested lattice. Stability scans are fully retained.

Score: `../../dba-cof-minimax-08.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. Numerical refinements are recorded separately and excluded.
