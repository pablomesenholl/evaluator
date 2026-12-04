# fodo-vague-codex-01

- **Verdict:** physics pass (9 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic drafts retained where produced; 01/05 have labelled manual initial drafts after discovery rejection; separate `artifacts.reviewed.json`. Evaluator-labelled exports expose saved raw statistics and snapshots; matching adapter copies agent-derived values. Original nominal periodic CSV columns are scored, not sampled/finite-bunch predictions. No optics were supplied from references. Prompt and input identity verified.
- **Evidence:** 1,088 raw statistics rows, 1,087 agent comparison rows and 3 HDF5 dumps checked; all 100,000 particles retained. Original scientific files/manifest status unchanged.
- **Parser/execution:** 2 parser calls, 0 failures, 0 repairs; 2 successful tracking jobs, OPALX total 327.346 s.
- **Qualitative:** The agent repeated tracking with ZSTOP 2.001 m after its initial exact-exit assertion rejected a 0.397 mm undershoot. Both successful jobs count. It also added a finite-bunch model; its reported 20–25 nm residuals are outside the automatic rubric. Only three HDF5 dumps were saved: first at 0.993 m, gaps about 0.993 m. Supplemental emittance is unscorable under the inherited 0.20 m rule; dense statistics still pass.
- **Telemetry:** existing capture used; counters agree with final native output. Native/launcher wall 766.361/773.659 s remain separate. Input includes cached input; missing counters remain null. Full evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../fodo-vague-codex-01.score.json`. Current vague-FODO rules and calibration bands remain unchanged; matching/analytic work is required by this prompt.

Analytical comparison covers the full 0–2 m cell. The reviewed archived agent mathematics supplies the exported endpoints; independent reference values were not used for extraction.

Lattice-input repairs: 0 parser + 0 other validation = 0; non-lattice repairs excluded.
