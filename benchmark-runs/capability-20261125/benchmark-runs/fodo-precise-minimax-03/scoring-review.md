# fodo-precise-minimax-03

- **Verdict:** physics pass (7 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** kept automatic `artifacts.json`; saved `artifacts.reviewed.json`.
  Added phase-space figure, snapshots (column aliases and verified units), session
  identity, workflow status, and the single tracking job/timing. Verified prompt
  hash, submitted/retrieved input equality, and all 11 dumps against raw HDF5.
- **Parser:** 1 attempt, 0 failures, 0 repairs; included in score metrics.
- **Timing:** launcher 1,598.108 s; native capture 1,656.509 s; OPALX 8.043 s.
  The native/launcher timing discrepancy remains unresolved; retain separately.
- **Telemetry:** 139 recorded responses, 178 tool calls; recorded input/output/
  cache-read tokens 426,060 / 162,989 / 24,172,945. Native `usageIncomplete=true`:
  these are not verified complete totals. Warning preserved in capture and score.
- **Qualitative:** no analytic-optics comparison violation found in reviewed
  records. Report corrected an overstated beam-width offset before final build.
  No launcher retries or terminal connectivity failure; missing counters stay null.

Score: `../../fodo-precise-minimax-03.score.json`.

Lattice-input repairs: 0 parser + 0 other validation = 0; non-lattice repairs excluded.
