# fodo-vague-codex-05

- **Verdict:** physics pass (9 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic drafts retained where produced; 01/05 have labelled manual initial drafts after discovery rejection; separate `artifacts.reviewed.json`. Evaluator-labelled exports expose saved raw statistics and snapshots; matching adapter copies agent-derived values. Original nominal periodic CSV columns are scored, not sampled/finite-bunch predictions. No optics were supplied from references. Prompt and input identity verified.
- **Evidence:** 1,359 raw statistics rows, 1,359 agent comparison rows and 22 HDF5 dumps checked; all 32,768 particles retained. Original scientific files/manifest status unchanged.
- **Parser/execution:** 2 parser calls, 1 failures, 1 repairs; 1 successful tracking jobs, OPALX total 107.633 s.
- **Qualitative:** One native parser failure was repaired by correcting comment syntax; particle file and physics stayed unchanged. The agent chose 32,768 particles, DT=2 ps and statistics every four steps. Vertical envelope RMS error is 1.411% (3% limit); the report attributes much of the offset to finite sampling and leaves the residual origin/convergence unresolved. All 22 dumps are available, although the agent analysis used statistics only.
- **Telemetry:** existing capture used; counters agree with final native output. Native/launcher wall 432.980/449.683 s remain separate. Input includes cached input; missing counters remain null. Full evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../fodo-vague-codex-05.score.json`. Current vague-FODO rules and calibration bands remain unchanged; matching/analytic work is required by this prompt.

Analytical comparison covers the full 0–2 m cell. The original analytical CSV already covers both endpoints.

Lattice-input repairs: 1 parser + 0 other validation = 1; non-lattice repairs excluded.
