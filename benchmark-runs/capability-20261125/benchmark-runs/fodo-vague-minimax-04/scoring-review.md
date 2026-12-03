# fodo-vague-minimax-04

- **Verdict:** physics unscorable; end-to-end unknown. Endpoint, matching and snapshot
  emittance checks pass; envelope history starts at 18.4 mm, beyond the 2 mm entrance
  window, and the analytic CSV also lacks entrance coverage. No extrapolation/limit changes.
- **Mapping:** draft preserved; reviewed mapping completes source identities, matching,
  analytic curve, all parser/job records. Raw SDDS exported and existing snapshot
  emittances copied with HDF5 particle counts under `output/<run>/evaluator-review/`.
  All 109 dumps verified. Archived prompt changed line endings/trailing spaces only;
  mapped a byte-exact copy of the launcher-staged original, preserving both versions.
- **Parser:** 5 calls, 2 failures, 2 parser repairs. Two failed tracking jobs precede
  success; the study summary omits failed job e79c596b941b3d8c. Missing failed-job timers
  remain unknown: OPALX subtotal 11.7485 s, complete sum null.
- **Telemetry:** incomplete usage; recorded input/output/cache-read
  611,265 / 251,359 / 36,646,678; native/launcher times 2,338.129 / 2,239.804 s.
- **Qualitative:** runtime source-name lookup errors were repaired; report incorrectly
  equates the numerical factors for mm mrad and micrometre mrad (factor 1,000 difference).

Score: `../../fodo-vague-minimax-04.score.json`.
