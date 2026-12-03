# Scoring and metric interpretation

Scores record the mapping/reference SHA-256, evaluator version, source hashes,
physics checks, supplemental checks, diagnostics, delivery and end-to-end outcome.
Current profiles are provisional. Historical scores retain their original reference
hash; rescore explicitly after a policy change rather than silently relabelling them.

| Benchmark | Independent checks |
| --- | --- |
| Precise FODO | Tracking endpoint, RMS envelope/exit-size errors and peak normalized-emittance drift; fixed particle count/cadence. |
| Vague FODO | Shared tracking checks plus matched momentum widths, signed correlations and the agent's analytic envelope. Endpoint/coverage policy remains under review. |
| Electron DBA-COF | Nominal/displaced closure, convergence, stability, seed agreement, transverse map and fractional-tune conventions. |
| Proton DBA lattice | Baseline reconstruction, permitted parameters, geometry, dispersion, symplecticity and matched model/native full tunes. |

FODO envelope RMS error is the RMS of pointwise relative errors against the
independent analytic curve, multiplied by 100. Exit-size error is signed relative
to the reference at the comparison position; acceptance uses its absolute value.
Peak normalized-emittance drift is measured relative to the first valid statistics
row. Reference parameters and tolerances are in `evaluator/references/`.
Correlations, centroid offsets and initial emittance discrepancies can be diagnostic
without determining the physics verdict. Supplemental checks remain separate.

## Mapping

Start with `evaluator map`, review the selected analysis and save a separate reviewed
mapping. `files` paths are relative to `analysis_root`; `run_files`, `parser_chains`
and `opalx_timings` use run-relative paths. Record every identifiable simulation,
including unsuccessful jobs and refinements. Keep original exports; evaluator-owned
normalization files belong in a distinct review directory. Examples are in `examples/`
and the published attempts. Never supply independent reference data to the agent.

## Resource measurements

- `wall_seconds`: native runner session/selected-turn timing.
- `launcher_wall_seconds`: separate monotonic launcher timing, including retry waits.
- `opalx_job_seconds_sum`: sum of mapped simulator main timers only when the job
  inventory has complete timing coverage. `opalx_timed_subtotal_seconds` retains
  available timers otherwise. Overlapping jobs, queueing and transfer waits mean
  this sum cannot simply be subtracted from agent wall time.
- Token counters preserve native definitions. Codex input includes cache reads;
  captured MiniMax input excludes them. Reasoning/cache-write counts are breakdowns
  or separate categories, not values to add blindly. Partial usage is not a verified
  complete total. The results exporter preserves native partial-usage flags.
- Parser repair iterations count a changed input digest immediately after an
  unsuccessful parse. A physics refinement after a successful parse is not a
  parser repair. Saved COF trials and reviews document those refinements separately.

## End-to-end outcome

`success` requires reviewed workflow completion, passing primary physics checks,
a completed analysis manifest and required deliverables. A known runner/workflow
or physics failure is `failed`; missing evidence yields `unknown`. Artifact presence
is not an assessment of report quality. The recorded reporting-workflow ambiguity
must be considered when interpreting missing reports.

`summarize` uses all active cohort attempts as its denominator. The published 40-run
sample excludes infrastructure failures and therefore does not estimate overall
service reliability. Exclusion reasons remain in the cohorts. Missing values remain
unknown, including unavailable approval wait, token categories or simulation timers.
