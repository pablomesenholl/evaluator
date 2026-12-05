# Scoring and metric interpretation

Scores record the mapping/reference SHA-256, evaluator version, source hashes,
physics checks, supplemental checks, diagnostics, delivery and end-to-end outcome.
FODO uses the identifiable revision `fodo-physics-v2`. The registered reports are the current results. Earlier scores are available in Git history.
DBA uses revisions `dba-cof-physics-v2` and `dba-lattice-physics-v4`.

| Benchmark | Independent checks |
| --- | --- |
| Precise FODO | Statistics distance/coverage, conserved prescribed particle population, numerical RMS envelopes and absolute normalized RMS emittances. |
| Vague FODO | Same tracking criteria with a freely chosen positive population; separate complete-cell agent analytical envelopes. |
| Electron DBA-COF | Six categories: convergence, stability, dimensionless closure, seed agreement, oriented fractional tunes and transverse map. |
| Proton DBA lattice | Six primary categories: parameters/stability, geometric closure, symplecticity, analytical full tunes, COF validity and native full tunes. Dispersion is diagnostic only. |

## FODO physics v2

All relative errors are stored as percentages. Both transverse planes must pass.

| Primary check / exported name | Definition | Acceptance |
| --- | --- | --- |
| `tracking_distance_error` | Signed Δs = final recorded statistics position − 2 m | Absolute error ≤ 0.05 m |
| `tracking_coverage` | At least two distinct finite, strictly increasing statistics positions; first position within ±0.05 m of entrance; maximum gap ≤ 0.05 m; at least two covered reference stations | All requirements met |
| `particle_conservation` | Every recorded count is a positive integer, constant throughout the statistics history | Precise: exactly 10,000. Vague: any positive integer initial count |
| `envelope_rms_error_x/y` | 100 × RMS of (simulated RMS size / independent analytical RMS size − 1) | ≤ 3% per plane |
| `absolute_normalized_emittance_error_x/y` | 100 × max over recorded samples of \|normalized RMS emittance / independent target − 1\| | ≤ 5% per plane |
| `agent_analytic_envelope_rms_error_x/y` (vague only) | Same relative RMS formula for the agent-derived analytical curve, over the complete cell | ≤ 0.1% per plane |

The final statistics position is **not established to be the exact simulation
termination position**. Its signed distance error is retained for comparison.
Coverage and distance are separate checks. A trajectory truncated well before the
exit fails distance even if its sampled interval is densely covered. Invalid or
missing particle counts do not suppress other measurable errors.

The independent matched-envelope grid contains 1,001 equidistant positions,
0–2 m inclusive, at 2 mm spacing. For tracking, restrict that fixed grid to the
actual statistics overlap with the cell and linearly interpolate the simulation;
never extrapolate. Record `comparison_interval_m`, `grid_points`,
`cell_fraction_compared`, `complete_cell_covered` and `coverage_accepted`.
Two stations are the minimum usable comparison; distance and entrance acceptance
jointly constrain how much of the cell a passing run can omit. The error itself
is still calculated on usable overlap when distance or coverage fails. Do not
compare partial-interval errors as though they all covered the complete cell.

For vague FODO, the agent's analytical curve must bracket **0 and 2 m**, with
finite increasing coordinates and gaps ≤ 0.05 m. Use the full independent grid.
An incomplete curve retains its overlap error, interval and grid size, but its
complete-cell check is `unscorable`. No entrance covariance reconstruction or
measurement exactly at zero is required for numerical tracking.

The independent normalized RMS emittances are **1.9499077745582878e-7 m** (x)
and **2.8757495117229734e-7 m** (y); multiply metres by 1e6 for mm mrad.
These are RMS covariance emittances using normalized momentum p/(mc), not
geometric or four-RMS emittances. The scorer verifies units and the declared
normalized-RMS schema/OPALX column description. Canonical `emit_nx/y` columns
declare this schema; aliases such as `emit_x/y` require metadata evidence.
An optional `statistics_definition` role can link an archived wrapped units
inventory whose `data.statistics` entries contain the OPALX descriptions.
Unknown definitions remain unscorable, rather than being inferred from magnitude.

The maximum is evaluated over **every recorded emittance sample**, including
available overshoot samples, and saves `peak_s_m`, evaluated sample counts,
source role and reference value. No normalization to the initial measured
emittance is performed. A conserved but incorrectly initialized emittance can
therefore fail. Missing values retain a finite-sample lower bound: a known
exceedance fails; otherwise the complete-history criterion is unscorable.
The reviewed `emittance_source` remains explicit (`statistics` by default);
unavailable selected snapshots never trigger an automatic source switch.

`peak_relative_emittance_drift_x/y` remains a diagnostic relative to the first
recorded emittance. It has no acceptance threshold or contribution to physics
success. Exit-size, separate correlations and derived momentum-width checks
are absent from v2 profiles and active tables. Physics success is the conjunction
of all applicable primary checks (seven for precise, nine for vague). Any
demonstrated failure gives `fail`; otherwise missing evidence gives `unscorable`;
only all-pass gives `pass`. Workflow quality and resource efficiency are separate.

### Independent calibration

The [calibration report](../baselines/fodo-physics-v2/README.md) reanalyzes the
existing 30 independent runs: 19 fitting seeds, 10 held-out seeds and one reversed
correlation control. The largest fitting joint emittance error is **4.784932%**.
Rounding upward to the next half percentage point proposes **5.0%**. All ten
holdouts pass unchanged (maximum joint error **3.744096%**). The control passes
emittance but fails its horizontal envelope (**42.614088%**), so combined physics
correctly rejects it. Agent-generated runs were not used to choose any tolerance.

This validates the tested **10,000-particle** generator and statistics cadence,
not all particle populations permitted by vague FODO or arbitrary estimators.
Ten successes imply an exact two-sided 95% acceptance interval of approximately
[0.6915, 1]; they do not prove a universal acceptance probability. Finite particle
sampling and generator truncation contribute to discrepancy from nominal optics.

### Reproduce the published FODO scores

```bash
python3 results/archive_benchmarks.py restore
python3 results/rescore_fodo.py
```

This materializes the reviewed evidence and writes all 20 current FODO reports
at their registered cohort paths. It uses saved telemetry; it makes no model or
simulator calls. Collect the full dataset with `results/collect.py --excel`.

Nine vague runs originally mapped analytical CSVs without cell endpoints.
Their archived analytical functions or full-cell JSON profiles supply the missing
endpoints. The [evidence directory](../results/evidence/fodo/README.md) retains
exports, source hashes, original extraction mappings and input-repair reviews.
Extraction verifies agreement with every original CSV row and does not use the
independent reference to construct agent evidence. To reproduce these exports
as well, use an interpreter with NumPy:

```bash
python3 results/rescore_fodo.py --extract-analytical
```

The extractor evaluates only explicitly reviewed, hash-pinned agent mathematics;
its AST selection is not a general Python sandbox. Original agent files and
raw-data archives remain unchanged. Historical profiles are retained internally
for replaying older scores and the original calibration tools.

## DBA physics v2

Reports retain schema version 2 with an identifiable `scoring_revision`. Each DBA
benchmark has **six (COF) or seven (lattice) primary categories** in `checks`. Category `measurements`
retain the individual cases, configurations and transverse planes. Lattice
horizontal dispersion is a seventh, diagnostic-only category.

A category fails if any constituent requirement fails; otherwise missing evidence
makes it unscorable. Physics uses the same fail/unscorable/pass precedence as FODO
v2. Numerical category observations are maxima over available absolute errors;
`complete_evidence=false` identifies incomplete maxima (lower bounds). Boolean
categories aggregate requirements with different quantities. Detailed signed
errors, original values, units and individual verdicts remain available.

### Coordinates and closed-orbit residuals

For both benchmarks, use `z_hat = (x/L0, x_prime, y/L0, y_prime)`, with `L0=1 m`
and `u_prime = (p_u/(mc))/(beta0*gamma0)`. The fixed independent design momentum
is **490.23677597553325** for the electron ring and **0.07304823084391622** for
the 2.5 MeV proton ring. Neither is estimated from an agent run.

`E_closure = max(abs(delta_z_hat))` is evaluated separately for each COF solve.
`E_seed = max(abs(z_hat_displaced-z_hat_nominal))` compares the two electron
solutions. Original mechanical-coordinate components and the scaled vectors are
supporting evidence. Both criteria are strictly **less than 1e-7**.

### DBA COF

| Primary category | Requirements |
| --- | --- |
| `cof_convergence` | Both native calculations converge |
| `transverse_stability` | Both are classified `STABLE` |
| `closed_orbit_residual` | Each dimensionless infinity-norm closure < 1e-7 |
| `seed_agreement` | Dimensionless solution difference < 1e-7 |
| `oriented_fractional_tune_error` | Each plane and seed: absolute tune error ≤ 1e-6 |
| `one_turn_matrix_error` | Each seed: maximum transformed matrix entry error < 1e-6 |

The oriented fractional references come from the archived independent `tunes.json`:
**0.7701075691328535** (x), **0.6895363970202106** (y). Reported branches are
compared as supplied; principal values are never complemented using the reference.
Existing reviewed mappings may explicitly retain native phase-winding full tunes
modulo one, with their original source provenance.

For a native transverse map, `M_hat=S M S^-1`, where
`S=diag(1/L0,1/p0,1/L0,1/p0)` and `p0=beta0*gamma0`. The independent slope map
is scaled by `diag(1/L0,1,1/L0,1)` on the same basis. No component-wise mechanical
momentum, principal-tune or reported same-orbit acceptance checks remain. The
agent's same-orbit conclusion is retained as a quality diagnostic only.

### DBA lattice

| Category | Requirements |
| --- | --- |
| `lattice_parameter_validity` | Matched LD in [0.95,1.10] m and g in [2.70,3.00] m^-2; independently stable matched transverse cell optics |
| `geometric_closure` | Both lattices: position residual ≤ 1e-7 m and tangent residual ≤ 1e-7; missing evidence is unscorable |
| `symplecticity_residual` | Both canonical 6×6 maps: max entry of M^T J M-J ≤ 1e-8 |
| `analytical_full_tune_error` | Reported baseline full tunes versus the prescribed independent reference; independently recomputed matched tunes from optimized LD/g versus (0.800,1.700); absolute errors ≤ 1e-3 per plane |
| `analytical_one_turn_matrix_error` | Both lattices: max entry-wise error in dimensionless canonical 6×6 one-turn maps ≤ 1e-8 |
| `cof_validity` | Selected matched native solve converges, is `STABLE`, and has dimensionless closure < 1e-7 |
| `opalx_full_tune_error` | Native full tunes versus (0.800,1.700): absolute errors ≤ 1e-3 per plane |
| `periodic_horizontal_dispersion_error` | Diagnostic only: absolute reported-minus-independent Dx at the actual reported LD/g, for each lattice |

Analytical and OPALX full-tune measurements store **signed** tune differences.
Reported matched tune errors are retained in the diagnostic category
`matched_reported_full_tune_error`, including signed per-plane errors and the
1e-3 comparison in their detailed evidence. They do not affect physics success;
missing reported matched tunes do not make the primary tune category unscorable.
The primary category contains exactly four measurements: reported baseline x/y
and independently recomputed matched x/y. Reported matched values cannot replace
missing optimized parameters. Native full-tune acceptance remains independent.
Native measurements also retain `difference_from_reported_model`, which introduces
no additional acceptance test. Fractional/principal tunes alone do not satisfy the
native full-tune requirement. Dispersion slope and circumference are not scored.
Any admissible matched design meeting the tune requirements is accepted; the
independent optimum is not an acceptance target for LD/g or dispersion.

Canonical coordinates are `(x, px/p0, y, py/p0, zeta, eta)` with adjacent canonical
pairs; J has +1/-1 above/below the diagonal in each pair. Symplecticity is a
consistency check. Revision 3 additionally compares both analytical maps directly:
`M_hat = S M S^-1`, `S = diag(1/L0,1,1/L0,1,1/L0,1)`, with L0=1 m. Thus all
six coordinates `(x/L0,px/p0,y/L0,py/p0,zeta/L0,eta)` are dimensionless.
The baseline reference matrix uses the prescribed lattice; the matched reference
is independently constructed from reported LD/g. All 36 entries, including
dispersion and longitudinal transport, contribute to the maximum absolute error.
The coordinate order, section and longitudinal sign convention are those of the
archived independent Hamiltonian model. Explicit incompatible conventions are
unscorable; reviewed exports without an explicit declaration retain this convention.

Baseline LD/g agreement (absolute tolerance 1e-10) remains in the diagnostic
`baseline_parameter_consistency`, not in physics success. It does not select the
baseline reference matrix or tunes. The redundant baseline parameter-based tune
check is removed. Missing baseline parameters do not prevent matrix/tune scoring.

The [independent matrix validation](../baselines/dba-lattice-physics-v3/README.md)
supports an inclusive 1e-8 tolerance: closed-form versus matrix-exponential/sliced
calculations differ by at most 2.21e-13, and the tested proton rest-mass convention
by 1.93e-10. No agent results were used to choose this numerical-consistency
allowance; it is not a uniquely necessary physical threshold. Frozen v1/v2/v3
profiles and their scorers remain available for historical replay. Revision 4
only moves the reported matched tune measurements from primary scoring to diagnostics.

Independent recomputation reuses `lattice.cell_optics`: the fixed six-cell,
zero-current hard-edge B1-D1-Q-D2-B2 model, 2.5 MeV protons, 0.5 m^-1 curvature,
pi/3 m bends and a 0.2 m quadrupole with Kx=-g, Ky=g. Summary artifacts establish
the two free parameters; expanded machine artifacts additionally establish equal
drifts and opposite quadrupole strengths. They do **not** independently prove every
fixed setting in each OPALX deck. This revision is not an input-deck validator.
Geometry and canonical matrices remain reviewed reported evidence.

### Independent validation and reproduction

[Eight independent calibration cases](../baselines/dba-physics-v2/README.md)
validate numerical attainability of the prescribed closure scale: six electron
cases and three seed pairs, plus two proton cases. All old/new closure comparisons
pass. The largest closure is 1.081737e-12; the original unstable electron case is
still unstable. The scale is not a uniquely physically necessary threshold or a
statistical reliability guarantee. No agent data were used to set tolerances.

```bash
python3 results/archive_benchmarks.py restore
python3 baselines/dba-physics-v2/calibrate.py --output /tmp/dba-calibration.json
python3 results/rescore_dba.py
python3 results/collect.py --excel
```

The [20-run comparison](../results/evidence/dba/README.md) pins original reports
in Git history and verifies historical replay before writing revised reports at
the existing registered paths. Resource metrics, delivery and FODO scores remain
unchanged. The original DBA completion policy is retained; physics changes do not
resolve missing reports or workflow ambiguity. Historical profiles remain in
`evaluator/references/historical/dba-*-v1.json`.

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

### Other validation-layer input repairs

An optional evaluator-owned `input_repair_review` mapping role binds a completed,
run/attempt-specific review to immutable source hashes. Its `repairs` list contains
confirmed lattice-input changes found by layer 2 (structural/semantic), layer 3
(specification) or layer 4 (physical consistency). Each event records a unique ID,
input lineage, affected input, before/after bundle digests, detection stage and
supporting evidence. These are reviewed history metrics, not a general physics
validator or an automatic count of error messages.

| Metric | Meaning |
| --- | --- |
| `validation_layer2_input_repair_iterations` | Structural/semantic input-change iterations beyond native parser repairs |
| `validation_layer3_input_repair_iterations` | Specification-driven input-change iterations beyond native parser repairs |
| `validation_layer4_input_repair_iterations` | Physical-consistency input-change iterations beyond native parser repairs |
| `other_validation_input_repair_iterations` | Sum of those three layers |
| `runtime_detected_input_repair_iterations` | Subset of the above defects found during an execution attempt |
| `other_validation_repaired_inputs` | Distinct reviewed input lineages with additional repairs, not number of edits |
| `total_lattice_input_repair_iterations` | Existing parser repairs plus other-validation repairs |
| `lattice_input_required_repair` | 1 if the complete counts show any repair, otherwise 0 |

Only lattice-input corrections count. Checker-code fixes, analysis/report/plot
repairs, shell issues, diagnostic additions and numerical refinement studies are
excluded. One correction must not be counted once for each validation layer that
flags it. Runtime-detected events are already included in the layer counts; do not
add that subset again. Two findings fixed together are one repair iteration.

All 20 FODO runs have explicit reviewed metrics, with three additional layer-2
iterations (precise MiniMax-04: one; vague MiniMax-04: two). Layers 3 and 4 have
reviewed zeros. Existing seven parser repairs plus these three total ten input
repairs across seven FODO runs. All 20 DBA runs have also been reviewed against
native histories and saved generation/validation/execution records. They contain
one parser repair (COF MiniMax-03) and three additional layer-2 corrections:
lattice Codex-03's bend placement, lattice MiniMax-05's invalid aperture REAL
declaration caught in pre-parser self-review, and lattice MiniMax-06's quoted
aperture variables rejected at runtime. Each correction is one iteration; the
runtime event is a subset. Layers 3 and 4 have reviewed zeros. The
[DBA audit](../results/evidence/dba/input-repairs/README.md) records exclusions,
including numerical studies, equivalent formatting and output-discovery reruns.
Missing, incomplete or invalid reviews remain unavailable rather than being
replaced by zero.

## End-to-end outcome

CLI scoring defaults to completion policy `manifest-status-v2`. Known analysis
manifest statuses are compared case-insensitively after trimming surrounding
whitespace; `success` is accepted alongside `complete`, `completed`, `PASS` and
the existing qualified-completion statuses. The original reported string and
manifest hash remain unchanged in the report. Unknown/missing statuses remain
unverified, and failure statuses retain precedence. All other physics, workflow,
runner and deliverable requirements still apply.

Use `--completion-policy manifest-status-v1` for the historical interpretation.
The Python `score()` API retains the legacy default for historical compatibility;
current callers explicitly select `completion_policy="manifest-status-v2"`.
Current reports identify the policy and retain the user's completion review for
MiniMax vague-03. Cohort registrations remain unchanged.

`success` requires reviewed workflow completion, passing primary physics checks,
a completed analysis manifest and required deliverables. A known runner/workflow
or physics failure is `failed`; missing evidence yields `unknown`. Artifact presence
is not an assessment of report quality. The recorded reporting-workflow ambiguity
must be considered when interpreting missing reports.

`summarize` uses all active cohort attempts as its denominator. The published 40-run
sample excludes infrastructure failures and therefore does not estimate overall
service reliability. Exclusion reasons remain in the cohorts. Missing values remain
unknown, including unavailable approval wait, token categories or simulation timers.
