# dba-cof-minimax-06

- **Verdict:** physics pass (6 primary categories, `dba-cof-physics-v2`); end-to-end unknown (final_report unmapped).
- **Simulation trials:** 4 execution jobs, 10 saved COF solves, all converged:
  8 STABLE, 1 UNSTABLE, 1 NON_UNIT_CIRCLE. Baseline nominal was UNSTABLE; displaced
  was STABLE. A 6-case study varied DT (1e-11 / 1.25e-12 s) and FD step (1e-6 / 1e-4).
  FD=1e-6 lost unit-circle classification. Final `004-refined` repeated both seeds at
  DT=1.25e-12 s, yielding STABLE for both. Full inputs/results: simulation-trials.json.
- **Parser:** 4 passing calls, 0 parser repairs; stability recovery required numerical
  refinement despite parser success. All 4 timers included, total 402.4371 s.
- **Mapping:** automatic schema unsupported; manual draft and separate reviewed mapping.
  Final outputs share one simulation/job; `004-refined:nominal` and `:displaced` are
  distinct calculation labels, not additional jobs. Native-data schema adapters retain
  source hashes, native full-tune fractional parts and explicit same-orbit finding.
  Prompt/input identity verified; no optics recomputation or original-file changes.
- **Telemetry:** incomplete usage flagged; input/output/cache-read
  451,238 / 230,381 / 38,023,549; native/launcher 1,971.681 / 1,885.354 s.

Score: `../../dba-cof-minimax-06.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. Numerical refinements are recorded separately and excluded.
