# Official benchmark baseline, 24 November 2026

The four committed prompts were reviewed at accelerator-agent commit
`69a814d5bd5aa602649368fabccc397fa15a2615`. No essential prompt edits were identified.
The runtime code and dependency lock are unchanged from the pilots. The two DBA
lattice attachments are registered and supplied automatically beside the prompt.

`baseline.json` freezes the scorer source, profile hashes, simulator identities,
runner versions, configurations and calibration evidence. The active roster is
`benchmark-runs/official-20261124/cohort.json` in the evaluator checkout. It contains
one fresh attempt per benchmark and runner, eight total. `registered-first-round.json`
is its initial registration snapshot. Pilot attempts stay in their original cohort.
Run additional rounds under new registered IDs; choose and record the total repeat
count before reviewing official outcomes. Five attempts per benchmark and model
would be 40 total, including these eight. Failed executions remain in the denominator.

## Run the first pair

From a terminal, use the evaluator checkout and check the frozen files:

```bash
cd "$HOME/semester-project/evaluator"
python3 baselines/official-20261124/verify.py
cohort=benchmark-runs/official-20261124/cohort.json
agent="$HOME/semester-project/accelerator-agent"
prompt="$agent/benchmarks/fodo-no-spacecharge-precise/input-prompt.md"
```

Both runners use full tool permission inside the mandatory outer Bubblewrap boundary.
Codex's inner sandbox is explicitly disabled. Configurations retain the pilot runner
reasoning defaults; neither specifies a reasoning override. Runner versions are
Codex 0.171.0 and MCode 0.7.9, with models `gpt-6.2-sol` and
`minimax/MiniMax-M3.1-Flash`. Login is completed on the host before a timed attempt.
Repeat preflight if credentials change or expire. It makes no model call or OPALX job:

```bash
python3 -m evaluator launch "$cohort" --id fodo-precise-codex-01 \
  --agent "$agent" --prompt "$prompt" \
  --config benchmark-runs/official-20261124/codex.json --preflight --check-network
python3 -m evaluator launch "$cohort" --id fodo-precise-minimax-01 \
  --agent "$agent" --prompt "$prompt" \
  --config benchmark-runs/official-20261124/minimax.json --preflight --check-network
```

After both pass, launch each actual attempt once:

```bash
python3 -m evaluator launch "$cohort" --id fodo-precise-codex-01 \
  --agent "$agent" --prompt "$prompt" \
  --config benchmark-runs/official-20261124/codex.json
python3 -m evaluator launch "$cohort" --id fodo-precise-minimax-01 \
  --agent "$agent" --prompt "$prompt" \
  --config benchmark-runs/official-20261124/minimax.json
```

For the other six registrations, use `fodo-vague-{codex,minimax}-01`,
`dba-cof-{codex,minimax}-01` or `dba-lattice-{codex,minimax}-01`, set the prompt to
its full benchmark directory name, and select that runner's same configuration.
All eight benchmark/runner network preflights passed during preparation. Repeat preflight if credentials or the setup change. The vague directory is
`fodo-no-spacecharge-vague`. DBA lattice's two attachments need no manual copying.
Alternate which model runs first between benchmark rounds. Sequential execution
avoids local resource competition. A launch failure consumes its ID; preserve its
record and register a fresh attempt if retrying.

## Retrieve and score

An attempt is saved under
`benchmark-runs/official-20261124/benchmark-runs/<attempt-id>/`.
Its `output/<run-id>/` is the generated study; `launch.json`, `sandbox.json`,
`stdout.log`, `stderr.log`, and native runner files under `home/` stay outside the
agent-visible source and output directories. The launcher does no automatic scoring.

Use the README's capture, map, bind and score workflow, passing the active cohort
and exact attempt ID. Review the study before recording its workflow outcome.
For example, after setting `run` to the actual generated output directory:

```bash
id=fodo-precise-codex-01
attempt="benchmark-runs/official-20261124/benchmark-runs/$id"
python3 -m evaluator map --run "$run" --benchmark fodo-no-spacecharge-precise \
  --output "$attempt/artifacts.json"
# Capture/bind native telemetry as described in the main README, then:
python3 -m evaluator score --cohort "$cohort" --id "$id" \
  --run "$run" --artifacts "$attempt/artifacts.json" --save
python3 -m evaluator summarize "$cohort"
```

Check each saved score's reference hash against `baseline.json`. Keep the original
runner streams, especially MiniMax's partial-usage indicators. No additional retry
transport qualification is required for this launch at the operator's request;
the existing two-retry policy stays enabled and its effective use must be reported
from actual logs.

## Reference decisions

Independent studies remain outside all sandboxes at
`../opalx-simulations/{FODO-no-spacecharge-1cell,dba-cof-1,dba-lattice}/for_benchmarking/`.
The canonical name is **dba-cof-1**, and the package directory is **for_benchmarking**.

- FODO retains 3% envelope/exit and 0.5% peak normalized-emittance drift. Thirty
  simulations used 10,000 particles: 19 fitting seeds, 10 holdouts and one reversed
  correlation control. The retained limits pass all holdouts and reject the control.
  The report's top-level `passed: false` refers to its tighter fitted candidate,
  which failed one holdout. This is why that candidate was rejected. Ten holdouts
  give limited confidence in the population success rate. Vague FODO's 0.1%
  deterministic width/analytic-curve and 0.001 correlation tolerances are prescribed
  numerical checks, not estimates from particle noise. Other populations were not
  calibrated.
- Electron DBA uses the exact independent slope map and oriented fractional tunes
  (0.770107569133, 0.689536397020). Recommended native settings are DOP853,
  DT=5e-12 s, MAXSTEPS=20000, MAXPATH=35 m,
  FDSTEP={6e-5,0.029414206598249892,6e-5,0.029414206598249892},
  SCALES={1,490.23677597553325,1,490.23677597553325}. Exact passing decks for
  both starts are in the reference package's `recommended/`. Half DT with the
  original differences is also valid. The original nominal case narrowly failed
  native stability. Keep map error <1e-6, each closure/seed difference <1e-7 in its
  coordinate units, and tune error <=1e-6.
- Proton DBA lattice retains full tunes (0.8,1.7), tolerance 0.001, and component
  closure <1e-7. Baseline and matched native cases both passed. DOP853,
  DT=1e-10 s, MAXSTEPS=50000, MAXPATH=35 m,
  FDSTEP={3e-5,2.1914469253174868e-6,3e-5,2.1914469253174868e-6},
  SCALES={1,0.07304823084391622,1,0.07304823084391622} are verified examples.
  This checks two machines rather than a full solver-convergence sweep. The
  matched analytic parameters are drift 1.039177049644023 m and g=2.81364535956628
  m^-2; nearby valid solutions are accepted by their independent tune calculation.

All three analytic exports regenerated successfully. Analytic targets do not depend
on the solver step. Native convergence, stability, closure and tune evidence still
matter, so numerical settings can affect scoring. The agent may choose any settings
that satisfy the same checks. Physics models and numeric acceptance values are
unchanged; profiles now carry reviewed-v1 metadata and calibration hashes. Original
pilot profile bytes are preserved in `pilot-profiles/`. Historical score reports
retain their original profile hashes; do not overwrite those scores.

The OPALX working-tree edit changes the HDF5 centroid header from `getCentroid()`
to `getMeanR()`. The pinned image's source already contains that exact change.
There is no image or blueprint update needed. Runtime snapshots use new agent
commit 69a814d while Magnus jobs retain their already pinned checkout c26b612;
backend job scripts and dependencies are unchanged between them.

Unrestricted internet and Magnus account history remain accessible. Local Bubblewrap
isolation cannot hide remote history or public references. Record the backend access
used, keep it consistent and avoid pooling results across changed setups. Full
end-to-end runner qualification exists for precise FODO; the other three official
first-round runs will also establish end-to-end evidence coverage for those tasks.

Before publication, commit the evaluator changes and independent reference packages,
archive raw ignored calibration runs, and record the final evaluator commit. This
bundle preserves manifests, reports and selected DBA native outputs immediately.
