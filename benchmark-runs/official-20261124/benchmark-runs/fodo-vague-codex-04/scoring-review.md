# fodo-vague-codex-04

- **Verdict:** 13/13 primary checks pass; automated end-to-end success. Supplemental snapshots: 2/2 pass.
- **Mapping:** automatic drafts retained where produced; 01/05 have labelled manual initial drafts after discovery rejection; separate `artifacts.reviewed.json`. Evaluator-labelled exports expose saved raw statistics and snapshots; matching adapter copies agent-derived values. Original nominal periodic CSV columns are scored, not sampled/finite-bunch predictions. No optics were supplied from references. Prompt and input identity verified.
- **Evidence:** 1,087 raw statistics rows, 1,087 agent comparison rows and 11 HDF5 dumps checked; all 50,000 particles retained. Original scientific files/manifest status unchanged.
- **Parser/execution:** 1 parser calls, 0 failures, 0 repairs; 1 successful tracking jobs, OPALX total 33.107 s.
- **Qualitative:** One successful run with 50,000 particles, DT=10 ps, and 11 dumps. No parser or tracking repair. The final report distinguishes nominal periodic optics from the sampled-covariance prediction and acknowledges that bunch-length and timestep effects were not isolated. Minor shell-tool/report-build issues were recovered; final PDF is build-v2.
- **Telemetry:** existing capture used; counters agree with final native output. Native/launcher wall 416.719/422.902 s remain separate. Input includes cached input; missing counters remain null. Full evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../fodo-vague-codex-04.score.json`. Current vague-FODO rules and calibration bands remain unchanged; matching/analytic work is required by this prompt.
