# Reproducible benchmark baseline and remaining work

## Readiness on 24 November 2026

The local setup is ready to start official attempts. The four committed prompts
were reviewed without finding an essential change. Independent analytic references
regenerate and the current scoring values are supported within the scope below.
No official LLM attempt was started during this preparation.

Use [the official workflow](baselines/official-20261124/README.md). Its
[manifest](baselines/official-20261124/baseline.json) freezes the new agent revision,
runner configurations, scorer source, scoring profiles and calibration evidence.
The active roster is `benchmark-runs/official-20261124/cohort.json`, with one fresh
attempt for each benchmark and model, eight total. Registrations include prompt
hashes and both DBA lattice attachments. Original pilot registrations are unchanged.

Run `python3 baselines/official-20261124/verify.py` before launch. Use the manifest's
profile hashes when reviewing each score. Explicitly preserve unsuccessful attempts
and missing telemetry. The cohort score command does not enforce this separate
manifest automatically.

## Frozen identities

| Component | Official local baseline |
| --- | --- |
| Accelerator-agent prompt/runtime source | `69a814d5bd5aa602649368fabccc397fa15a2615` |
| Magnus job checkout | `c26b61283c4078c2647dd1e764426dba5e3b6ed8` |
| Blueprint-definition source commit | `d00654114255ef5740cc5c6f41b8021d7d9c6346` |
| OPALX image | `opalx@sha256:1aebe286fc6699e9707caf0361c174189e03ce9cde800f6ef15d84fc16d80be0` |
| OPALX executable source | `147a7ef7afb916fff41d30447fca4d7af00f4861` |
| Codex | 0.171.0, model `gpt-6.2-sol`, fresh runtime `prepared-codex-210a2f6dcfa63a85` |
| MiniMax | MCode 0.7.9, model `minimax/MiniMax-M3.1-Flash`, fresh runtime `prepared-minimax-3e753b4c80d61401` |
| Runner permissions | Full tool permission within mandatory outer Bubblewrap; Codex inner sandbox disabled explicitly |
| Reasoning | Existing runner defaults, no new override |
| Independent-reference repository source | `14eff7e606dc230284e6802d8c431b44ab2500bf`, plus checksummed prepared reference packages |
| Evaluator | Working tree based on `4da991a4ad1bc16240b3637b834386263199c856`; exact Python/JS source hashes in manifest; commit before publication |

The new agent source contains the blueprint pins already deployed. Backend scripts
and the dependency lock are unchanged. The simulator job checkout therefore remains
at its existing immutable revision without needing a new image or blueprint.

The OPALX local uncommitted edit changes the HDF5 centroid header from
`getCentroid()` to `getMeanR()`. The pinned image's source already contains that exact
change. It does not require an image rebuild. Leave this local edit alone.

## Reviewed independent references

Canonical packages under `/home/pablo/semester-project/opalx-simulations`:

| Benchmark | Reference package | Decision |
| --- | --- | --- |
| FODO precise/vague | `FODO-no-spacecharge-1cell/for_benchmarking` | Keep 3% envelope/exit and 0.5% peak normalized-emittance drift |
| Electron DBA COF | `dba-cof-1/for_benchmarking` | Use passing double-fd decks in `recommended/` as numerical examples; keep analytic targets and limits |
| Proton DBA lattice | `dba-lattice/for_benchmarking` | Keep analytic geometry/maps/dispersion, full tunes (0.8,1.7) with 0.001 tolerance and native closure/stability checks |

All eight benchmark/runner network preflights passed, including both DBA lattice attachment checks. The full suite passed 58 tests. The offline scorer rehearsal passed 27 electron COF and 32 lattice checks.

All three offline analytic exports regenerated successfully. The 38 numerical
calibration cases used the pinned serial OPALX image. Executed inputs and native
output hashes were checked against their batch manifests/reports. Reports,
manifests, source manifests, summaries and selected native DBA outputs are preserved
in `baselines/official-20261124/calibration/`; raw full runs remain in the independent
packages. Four profile files now have reviewed-v1 metadata. Scoring numbers and
calculations are unchanged. Original pilot profile bytes remain archived in the
bundle; existing pilot score reports retain their historical reference hashes.

FODO used 19 fitting seeds, 10 holdouts and one reversed-correlation control, all at
10,000 particles. The retained bands passed all holdouts and rejected the control.
The tighter fitted candidate failed one holdout, explaining the report's top-level
`passed: false`. Ten successes give only about a 69% two-sided exact 95% lower bound
on the underlying success probability. Other populations are untested. Vague
FODO's deterministic 0.1% width/analytic-curve and 0.001 correlation tolerances are
prescribed model checks, separate from tracking-noise calibration.

Electron COF converged in all six cases. The original nominal case narrowly failed
native stability. Both starts passed with doubled finite differences at 5 ps, and
also with the original differences at 2.5 ps. Prefer the passing 5 ps double-fd
example with MAXSTEPS=20000, MAXPATH=35 m,
FDSTEP={6e-5,0.029414206598249892,6e-5,0.029414206598249892}. The worst slope-map error
was about 2.21e-8. Keep map error <1e-6, coordinate closure and seed differences
<1e-7, and tune error <=1e-6. Oriented fractional tunes are approximately
(0.770107569133,0.689536397020); native principal tune complements must be interpreted
consistently. Numerical settings matter for native stability and convergence even
when the ideal reference is analytic. Agents may choose other valid settings.

Proton lattice baseline and matched native cases were stable and converged, with
both full tunes available. Maximum native/analytic disagreement was about 6.1e-10.
These two cases validate the model and an example solver configuration, rather than
a complete time-step/finite-difference convergence sweep. Native tunes, closure,
stability and model evidence remain required in agent results.

## Qualification and next actions

1. Choose and record the repeat count before reviewing official outcomes. Five per
   benchmark/model would make 40 attempts, including the eight registered first
   cases. Register additional rounds with new IDs at the same commit.
2. Verify the frozen baseline and repeat native preflight for the chosen benchmark
   and runner if login or setup changes. Network preflights make no LLM calls.
3. Launch the first official precise FODO pair using the workflow commands. Then
   run the other registered benchmark/model combinations, alternating run order.
   Avoid simultaneous runs when measuring laptop wall time.
4. Capture native telemetry, inspect chat logs/artifacts, map, bind and score every
   attempt. Check the saved reference hashes against the manifest and keep backend
   identities with the results. Do not silently exclude failed attempts.
5. Commit evaluator changes and independent-reference packages, archive raw ignored
   calibration runs and record final evaluator/reference commits before publication.
   No evaluator commit has been made as part of this preparation.

Precise FODO already has successful Codex and MiniMax pilot results. MiniMax 05
completed with passing reviewed physics/delivery; its token telemetry is marked
partial in the native log. Runs 03/04 retain their provider HTTP 502 failures.
End-to-end analyzer evidence coverage for the other three benchmark prompts will
be qualified by their first official attempts; avoid claiming completed agent
qualification for those tasks in advance.

The existing MiniMax two-retry configuration remains enabled. Further validation
of transport interception is deferred at the operator's request. A successful run
without a retry is not evidence that the retry wrapper intercepted a failed request.
Record observed retries, provider failures and partial usage without fabrication.

Bubblewrap isolates local files. Unrestricted internet and the shared Magnus
account can still expose public material and prior backend jobs. Keep backend
access consistent, document it, and treat this limitation explicitly in comparisons.
