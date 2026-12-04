# Scoring review: fodo-precise-minimax-02

The saved automated verdict is **physics pass; end-to-end success**. All seven
primary numerical checks and both supplemental snapshot emittance checks pass
against the frozen `reviewed-v1` precise FODO reference. This does not constitute
a complete review of scientific interpretation or compliance with every prompt
instruction; see the qualification below.

## Mapping review

- `artifacts.json` is the unchanged automatic mapper output.
- `artifacts.reviewed.json` is the separate mapping used for scoring.
- The manifest lists CSV basenames although the files live under `data/`.
  Added statistics and snapshot CSVs and their existing metadata sidecars.
- Mapped OPALX `emit_x` / `emit_y` as normalized emittances using their explicit
  metadata descriptions and metre units. Statistics provide the primary checks;
  particle snapshots provide supplemental emittance checks.
- Added the last-dump phase-space figure. Both first- and last-dump figures exist.
- Added the run prompt, attempt/session identity, completed workflow status, and
  the ordered failed-then-successful parser chain. Retained the automatically
  identified single tracking job and its timing file.
- Verified the saved prompt SHA-256 against launch metadata and that submitted
  and retrieved simulation inputs have identical bytes. Independently checked
  both transverse RMS sizes, normalized emittances, and 10,000-particle counts
  for all 11 CSV snapshots against the raw HDF5 particle arrays.

## Telemetry

`usage.json` was captured with the existing evaluator capture command from the
attempt's native SQLite session `mvs_482a9dd9988146b7827cbb0961421e30`.
Input/output/cache-read counts agree with the successful native `exec.result`,
which reports `usageIncomplete: false`. No launcher retries occurred.

- Native captured runner time: 1,426.517 s; launcher time: 1,442.885 s, retained
  separately in `launch.json`.
- Tracking time: 5.903 s, from the single job's `timing.dat`; excludes parse-only
  checks and Magnus scheduling/transfer overhead.
- Input tokens: 505,693; output: 169,266; cache-read: 26,709,248.
- Model responses: 132; tool calls: 174.
- Parser checks: two, one unsuccessful, one repair iteration.

Unsupported fields in the score, including approval wait and total tokens, remain
null. No missing counters were reconstructed. Cache-read tokens are reported
separately rather than assumed to be included in the input-token counter.

## Problems and qualifications

The initial parser rejected trailing commas before semicolons on DRIFT
statements. MiniMax corrected these, passed validation, and then ran tracking
successfully. This repair remains counted rather than being removed from metrics.

MiniMax initially claimed the supplied beam was unmatched because it multiplied
transport matrices in the wrong order. It later corrected and documented that
interpretation; the supplied input parameters were not changed. However, this
auxiliary analytic-optics calculation/comparison conflicts with the precise
prompt's instruction to skip analytic optics. The final report's statement that
no independent analytic comparison was performed is inconsistent with the
correction history in `simulations/001-fodo-main/progress/validation.md`.
The automated scorer does not assess this instruction-following issue. Retain
it as a qualitative qualification rather than silently treating the automated
success label as a claim of perfect task compliance.

The native analysis also records 33 skipped momentum comparisons due to ambiguous
`.stat` momentum unit labels. These do not affect the explicitly documented
normalized-emittance units or the checked raw-particle observables. The first
particle dump is at approximately 0.184 m, so entrance diagnostics use the much
earlier statistics row at approximately 0.00184 m.

The immutable score is `../../fodo-precise-minimax-02.score.json`. Source artifacts,
reference tolerances, evaluator code, and other benchmark attempts were unchanged.

Lattice-input repairs: 1 parser + 0 other validation = 1; non-lattice repairs excluded.
