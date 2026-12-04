# fodo-vague-codex-02

- **Verdict:** physics pass (9 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic drafts retained where produced; 01/05 have labelled manual initial drafts after discovery rejection; separate `artifacts.reviewed.json`. Evaluator-labelled exports expose saved raw statistics and snapshots; matching adapter copies agent-derived values. Original nominal periodic CSV columns are scored, not sampled/finite-bunch predictions. No optics were supplied from references. Prompt and input identity verified.
- **Evidence:** 5,436 raw statistics rows, 5,436 agent comparison rows and 55 HDF5 dumps checked; all 50,000 particles retained. Original scientific files/manifest status unchanged.
- **Parser/execution:** 2 parser calls, 1 failures, 1 repairs; 1 successful tracking jobs, OPALX total 406.859 s.
- **Qualitative:** One native parser failure was repaired by correcting comment syntax, with the same particle file and physics. DT=2 ps and 50,000 particles produced 5,436 statistics rows and 55 dumps. The additional longitudinal-offset model reports about 2 nm discrepancies; that claim and timestep convergence are not independently graded by the scorer.
- **Telemetry:** existing capture used; counters agree with final native output. Native/launcher wall 927.569/934.642 s remain separate. Input includes cached input; missing counters remain null. Full evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../fodo-vague-codex-02.score.json`. Current vague-FODO rules and calibration bands remain unchanged; matching/analytic work is required by this prompt.

Analytical comparison covers the full 0–2 m cell. The reviewed archived agent mathematics supplies the exported endpoints; independent reference values were not used for extraction.

Lattice-input repairs: 1 parser + 0 other validation = 1; non-lattice repairs excluded.
