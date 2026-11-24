# Accelerator run evaluator

Score saved accelerator-agent exports for **precise FODO, vague FODO, DBA-COF, and DBA lattice tune matching**, record runner and OPALX metrics, and summarize end-to-end outcomes over a roster of attempts. Scoring runs offline with Python 3.10+ and the standard library. The same command works for Codex and MiniMax. The scoring profiles are provisional.

## Official baseline for the next runs

The reviewed baseline uses accelerator-agent commit `69a814d5bd5aa602649368fabccc397fa15a2615` and the existing pinned OPALX image and Magnus blueprints. See [the official run instructions](baselines/official-20261124/README.md) for the prepared eight-attempt first round, exact commands, calibration decisions and frozen hashes. Run `python3 baselines/official-20261124/verify.py` before starting. No official model run was started during preparation.

## Launch a registered benchmark on WSL2

Use a WSL2 Linux filesystem and an Ubuntu 24.04-style distribution with Python 3.12, Git, CA certificates, Bubblewrap and working user/PID namespaces. Install the OS tools with `sudo apt install bubblewrap git ca-certificates python3.12`. Run the following commands from the evaluator checkout using `python3 -m evaluator`. If you installed the package into an active Python environment with `python -m pip install .`, you can also use the `evaluator` executable. The scoring commands work with Python 3.10+.

### First benchmark from a checkout

Use a WSL terminal in this repository. Install `uv`, the runner CLI and the distribution Python 3.12 interpreter. Log in to the runner and Magnus on the host. Set `CODEX_MODEL` in your shell to your exact model ID. Each registered attempt identifies one runner, model, prompt and source commit.

```bash
agent=../accelerator-agent
benchmark=fodo-no-spacecharge-precise
prompt="$agent/benchmarks/$benchmark/input-prompt.md"
mkdir -p pilots/fodo
cohort=pilots/fodo/pilot.json
id=fodo-codex-01
python3 -m evaluator register "$cohort" --id "$id" --runner Codex --model "$CODEX_MODEL" \
  --agent-revision "$(git -C "$agent" rev-parse HEAD)" --benchmark "$benchmark" --prompt "$prompt"
python3 -m evaluator prepare "$cohort" --id "$id" --agent "$agent" --prompt "$prompt"
```

For MiniMax use a separate ID, `--runner MiniMax` and its exact model ID. The **existing precise FODO pilot** has a completed Codex run and prepared runtimes for both runners. To register and run the next MiniMax attempt using the same model, prompt and agent revision, use the following commands from the evaluator checkout:

```bash
pilot=benchmark-runs/fodo-pilot
common=("$pilot/pilot.json" --agent ../accelerator-agent \
  --prompt ../accelerator-agent/benchmarks/fodo-no-spacecharge-precise/input-prompt.md)
minimax_config="$pilot/minimax-launch-0.7.9.json"
minimax_id=fodo-minimax-05

python3 -m evaluator register "$pilot/pilot.json" --id "$minimax_id" \
  --runner MiniMax --model minimax/MiniMax-M3.1-Flash --benchmark fodo-no-spacecharge-precise \
  --agent-revision c26b61283c4078c2647dd1e764426dba5e3b6ed8 \
  --prompt ../accelerator-agent/benchmarks/fodo-no-spacecharge-precise/input-prompt.md

python3 -m evaluator launch "${common[@]}" --id "$minimax_id" --config "$minimax_config" --preflight --check-network

python3 -m evaluator launch "${common[@]}" --id "$minimax_id" --config "$minimax_config"
```

Check that preflight passes before entering the launch command. The existing pilot's Codex configuration uses evaluator Bubblewrap as the sandbox boundary. For a new runtime, run the preflight command printed by `prepare`. It exercises the headless runner, checks the Python and Magnus installations and probes GitHub and Magnus. With the default Codex settings it also runs a harmless command through the inner sandbox. A passing preflight prints the evidence directory and the command that starts the actual benchmark. Model usage and simulation jobs can begin at launch.

Preparation installs locked dependencies in a per-user bundle under `~/.local/share/evaluator/runtimes`. It uses the committed project metadata and the system Python 3.12 interpreter. It stages the installed standalone Codex release or the active MCode release with its Node runtime. Rerun the same command after a failed download. Use `--offline` if all locked distributions are cached. A completed matching bundle can be reused. Explicit configurations can still select an existing bundle from the user directory or from `/opt/evaluator-runtimes`. Run outputs go under `benchmark-runs/<id>/` beside the cohort.

The current MiniMax pilot configuration stages MCode 0.7.9 in runtime `prepared-minimax-354655251840fe36`, sets `--permission full` and enables two model-request retries. Attempts 03 and 04 used MCode 0.7.7 and ended with model-service HTTP 502 errors.

Add `"minimax_retry": {"max_retries": 2}` to a MiniMax launch configuration to enable bounded HTTP recovery. The accepted values are 1 or 2. Omitting the option uses the ordinary runner command. It requires `mcode exec --permission full` and argument prompt delivery. The transport wrapper retries only HTTP 502, 503 and 504 from MiniMax model-generation endpoints for the registered model, with identical request bytes. The budget applies across the entire runner process. The first retry waits 5 seconds, and the second waits 20 seconds. A successful response goes directly to MCode, including its original stream. A subsequent stream failure ends through the runner's normal error handling.

The runner stays in the same process and session during these retries. Completed tool results and temporary files remain available. `retry-events.jsonl` records HTTP status, request ordinal and retry timing outside the agent filesystem. It excludes request bodies and credentials. `launch.json` records the policy, helper hash, request retry count and measured retry wait. `launcher_wall_seconds` includes those waits. An interruption can leave `retry_wait_incomplete: true`. The original runner output and its partial-usage flags remain in `stdout.log`; use `capture` for available native session usage. MCode may also perform its own internal retries. The evaluator event log identifies the retries it adds.

### Manual runner configuration and registration

Authenticate the Magnus CLI to the intended backend before launch. Select a benchmark-scoped account and configure the registered OPALX blueprints there. The default credential selection binds `~/.magnus/config.json` read-only and adds `~/.codex/auth.json` for Codex. Supplying `credentials` replaces that list. Use runner-specific credential files for the same purpose. Host environment variables, Git credentials, runner histories and Docker sockets are excluded. Use valid credentials for the duration of the run. A client that requires in-place credential refresh may need a freshly authenticated account before launch.

For Codex, use a login that stores credentials in `~/.codex/auth.json`. Save the following as `codex-launch.json`.

```json
{
  "runtime": "fodo-v1",
  "credentials": [".magnus/config.json", ".codex/auth.json"]
}
```

By default the command runs `codex exec` in a new session, requests JSON events, selects the registered model, and sends the exact prompt on stdin. The inner Codex sandbox uses workspace-write with network access. Some Linux/WSL2 installations deny a nested Bubblewrap namespace. If you have explicitly chosen to rely on the outer sandbox alone, set `command` in the Codex config to the following array. The launcher always builds and tests its own Bubblewrap boundary first.

```json
["codex", "exec", "--skip-git-repo-check", "--json", "--dangerously-bypass-approvals-and-sandbox", "--model", "{model}", "-"]
```

For MiniMax Code 0.7.7, sign in on the host before benchmarking with `mcode login --region cn` or `mcode login --region global`, as appropriate for your account. Select both `auth.json` and `auth-state.json` from the resulting `cn` or `en` directory. MiniMax indexes its credential by the absolute data directory, so the evaluator exposes an attempt-local directory at that path and mounts only the selected credentials read-only. Preflight checks the local login record and expiry without initiating login or a model request. Run it before the timed attempt.

```json
{
  "runtime": "fodo-v1",
  "credentials": [
    ".magnus/config.json",
    ".minimax/auth/prod/cn/mcode-public/auth.json",
    ".minimax/auth/prod/cn/mcode-public/auth-state.json"
  ],
  "command": ["mcode", "exec", "--output-format", "json", "--model", "{model}", "{prompt}"],
  "prompt_delivery": "argument"
}
```

Use `stdin` for a runner that reads a prompt stream. Use `file` with a standalone `{prompt}` argument for a runner that accepts a filename. With `argument` the launcher substitutes the prompt bytes as one process argument, subject to Linux argument size and NUL restrictions. `--exec PROGRAM ARG ...` as the last launcher option overrides the configured vector. Commands and wrappers are operator-supplied. Select a fresh local session and the registered model. Command arguments are recorded, so keep secrets in credential files.

Set `CODEX_MODEL` and `MINIMAX_MODEL` to your exact model IDs, then register both attempts using the same prompt and revision.

```bash
python3 -m evaluator register pilot.json --id fodo-codex-01 --runner Codex --model "$CODEX_MODEL" \
  --agent-revision "$revision" --benchmark "$benchmark" --prompt "$prompt"
python3 -m evaluator register pilot.json --id fodo-minimax-01 --runner MiniMax --model "$MINIMAX_MODEL" \
  --agent-revision "$revision" --benchmark "$benchmark" --prompt "$prompt"
```

### Preflight, launch and retrieve evidence

For `dba-lattice`, also pass `--agent "$agent"` to `register`, using the same checkout as for `prepare` and `launch`. Registration records the SHA-256 of `benchmarks/dba-lattice/cell.json` and `benchmarks/dba-lattice/theory.md` from the registered commit. The launcher verifies those hashes and places the files beside `input-prompt.md` at the read-only `/agent` root. Use a fresh attempt ID for a legacy DBA lattice registration that lacks the attachment hashes.

```bash
common=(pilot.json --agent "$agent" --prompt "$prompt")
python3 -m evaluator launch "${common[@]}" --id fodo-codex-01 --config codex-launch.json --preflight --check-network
python3 -m evaluator launch "${common[@]}" --id fodo-minimax-01 --config minimax-launch.json --preflight --check-network

python3 -m evaluator launch "${common[@]}" --id fodo-codex-01 --config codex-launch.json
python3 -m evaluator launch "${common[@]}" --id fodo-minimax-01 --config minimax-launch.json
```

Preflight tests the mounts, write locations, configured runner, Python imports and Magnus CLI. A custom executable receives a lookup check. Adding `--check-network` probes GitHub with Git and lists Magnus blueprints using the supplied credentials. Preflight starts no model or simulation and writes diagnostics in a separate `.preflight-*` directory. A namespace failure, missing runtime or failed probe aborts execution. Inspect `stderr.log` and `launch.json` at the printed path. Each real launch claims its directory exactly once, including failures. Register a new ID for a retry.

Under `benchmark-runs/<attempt-id>/` beside the roster, `output/<run-id>/simulations/` contains the agent's work. `launch.json` contains registration, configuration, launcher wall time, exit information and any recognized native session ID. `sandbox.json` records the Bubblewrap argv and probe. `stdout.log` and `stderr.log` contain the runner streams and probe diagnostics. `home/` preserves native runner state for capture. Protect the attempt directory as private account data. A force-killed launcher can leave the initial launch record and partial logs. Exit 0 means the runner exited successfully or preflight passed. Exit 1 means runner failure, exit 2 means a launch error, and exit 130 means interruption. Physics scoring is a separate step.

For example, set `run` to the directory actually produced and `session` to its verified native ID. For Codex, select the matching rollout. For MiniMax, use `--runner minimax` and `--source "$attempt/home/.minimax/v2/sqlite/runtime-state.sqlite"`. Use `sessions` to identify native IDs and turns, especially if stdout lacked an identifier.

```bash
id=fodo-codex-01
attempt="benchmark-runs/$id"
run="$attempt/output/$RUN_ID"
source_file=$(find "$attempt/home/.codex/sessions" -name "rollout-*-$session.jsonl" -print -quit)
python3 -m evaluator sessions --runner codex --source "$source_file" --run "$run"
python3 -m evaluator capture --runner codex --id "$id" --session-id "$session" \
  --source "$source_file" --output "$attempt/usage.json"
python3 -m evaluator map --benchmark "$benchmark" --run "$run" --output "$attempt/artifacts.json"
python3 -m evaluator score --cohort pilot.json --id "$id" --run "$run" --artifacts "$attempt/artifacts.json" \
  --telemetry "$attempt/usage.json" --save
python3 -m evaluator summarize pilot.json
```

For turn-level attribution, use the existing `bind` workflow with the same explicit native source, cohort, ID and mapping. When native evidence is missing, omit the relevant telemetry and retain the launcher logs. Launcher elapsed time includes preparation and checks and is recorded independently of native timing. A run that produced no scorable output can be reviewed and recorded with `evaluator fail`.

**Isolation limits.** The filesystem boundary controls local visibility. Unrestricted networking includes GitHub, reachable host services and the Magnus backend. An agent can retrieve public benchmark material or transmit data accessible to it. Magnus job history and artifacts follow the account's backend permissions across sessions. Use dedicated backend accounts or projects and record the server-side access available to each runner. The operator, installed runtime, OS and registered source are trusted. Keep them stable during launch. Bubblewrap shares the host kernel and the launcher imposes no CPU, time, disk or remote job quota.

## Score the saved example

From this directory, run the following command.

```bash
python3 -m evaluator score \
  --run ../accelerator-agent/output/fodo-no-spacecharge-precise-20261117T211012Z \
  --artifacts examples/artifacts.json
```

The terminal summary shows the physics verdict and each measured value with its target and tolerance. Add `--json > score.json` to save the detailed report in this directory. It includes file paths, column selections, SHA-256 hashes, scorer version and diagnostics. The command reads the saved run in place. For the other saved run ending in `212000Z`, use `examples/artifacts-212000Z.json`, which maps its differently named distribution figure.

For DBA, telemetry, and the end-to-end success rate, see [Attempt metrics and cohorts](#attempt-metrics-and-cohorts).

For an installed command, run `python -m pip install .` in your preferred virtual environment, then use `evaluator score --help` from any directory.

## Score any of the four benchmarks

From this directory, set `run` to the saved run directory. These commands create a mapping in the evaluator workspace and print the score.

```bash
run=../accelerator-agent/output/dba-lattice-20261115T232259Z
python3 -m evaluator map --run "$run"
python3 -m evaluator score --run "$run" --artifacts "score-${run##*/}/artifacts.json"
```

The mapper recognizes the four benchmark names as directory prefixes. For other run names, pass `--benchmark fodo-no-spacecharge-vague` or the applicable profile to `map`. If discovery finds several final analyses, select the directory with `--analysis`. Review missing roles in the generated mapping. File roles can point to any compatible exports under the run. The same registration, telemetry, reviewed workflow status, and cohort commands apply to all four profiles.

| Benchmark | Physics evidence and interpretation |
| --- | --- |
| `fodo-no-spacecharge-precise` | The measured envelope, exit, tracking length and emittance conservation use the existing matched-cell profile. Entrance emittance, correlation and centroid remain diagnostics. |
| `fodo-no-spacecharge-vague` | Adds independent checks of the **agent's analytic calculation**. Each derived entrance momentum width has a prescribed 0.1% relative tolerance, each signed correlation an absolute tolerance of 0.001, and the predicted periodic envelope a prescribed 0.1% RMS relative tolerance per plane. These quantities are deterministic. The simulation envelope retains its separate 3% band. The prompt leaves the population open, so each history must retain its initial positive integer count. Statistics and analytic export gaps up to 5 cm are accepted. |
| `dba-cof` | For both selected seeds, scores convergence, reported stability, four closure components, and principal fractional tunes. Agreement of the two closed orbits tests seed independence. The transverse one-turn map checks the linear dynamics beyond its eigenphases. |
| `dba-lattice` | Checks the baseline and matched model separately from the accepted OPALX calculation. The independent optimum is **1.03917705 m** per drift and **2.81364536 m⁻²** for the quadrupole magnitude. Nearby solutions are acceptable inside the prompt's bounds when their independently computed full tunes satisfy **0.800 ± 0.001** and **1.700 ± 0.001**. The model checks include circumference, periodic dispersion and slope, and the maximum absolute entry of the canonical one-turn symplecticity defect. Exported position and tangent closure are checked when present. COF must converge, report stability, pass the component closure bounds, and supply both full tunes. Missing full tunes leave that verification unscorable. |

**Vague FODO mapping.** The `matching` JSON role accepts `x` and `y` objects with `sigma_p_mc` and `correlation` (or `rho`), or the agent's 2×2 geometric entrance covariance in position and slope. The independent reference supplies the reference momentum conversion. The `analytic_curve` role is a CSV with mapped `s`, `rms_x`, and `rms_y` and unit metadata, just like `statistics`. Select the agent's nominal matched prediction. The profile pins the shared independent envelope by SHA-256. Agent-written scripts do not need to execute during scoring.

**DBA lattice mapping.** Map `baseline` and `matched` to their individual model exports and `cof` to the analyzer's closed-orbit summary or multi-simulation verification JSON. For a multi-simulation export, `cof_simulation` identifies the accepted deck. The mapper reads the manifest's accepted simulation when available. The independent hard-edge calculation uses the reported drift and quadrupole parameters to propagate the cell phase and dispersion. The full model tune uses the exported cell-phase reconstruction when supplied. OPALX full tunes come from the accepted COF evidence. The reference profile records hashes of the independent baseline and matched design files. Supplemental draft numerical bands are 1 µm for circumference, 1e−5 m and 1e−6 for dispersion and slope, and 1e−8 for the map defect.

**DBA-COF retries.** A comparison containing several refinements of a seed needs an explicit selection. For the saved two-seed example:

```bash
run=../accelerator-agent/output/dba-cof-20261112T132958Z
python3 -m evaluator map --run "$run" --nominal 007-nominal-fd --displaced 008-displaced-fd
```

The mapper binds each selected comparison row to the analyzer orbit export identifying the same source. For resource totals covering several simulations and parser attempts, record the complete timing list and ordered parser chains as in the existing DBA-COF example. Automatic discovery focuses on physics evidence. DBA-COF design is outside these four profiles.

## Automatically map and score a precise FODO run

Run these commands from the evaluator directory. Set `run` to the saved run you want to score.

```bash
run=../accelerator-agent/output/fodo-no-spacecharge-precise-20261120T101848Z
python3 -m evaluator map --run "$run" --output fodo-artifacts.json
python3 -m evaluator score --run "$run" --artifacts fodo-artifacts.json
```

The mapper creates a new JSON file. With no `--output`, it writes `score-<run-name>/artifacts.json`. If a reviewed mapping already exists at that default path, it can be passed directly to `score`. To record a reviewed workflow outcome in a fresh mapping, add `--workflow-status completed`, `failed` or `cancelled` after reading the study record. Without a reviewed outcome, a run can pass physics and have an unknown end-to-end outcome.

The mapper supports the saved `fodo-no-spacecharge-precise-*` layout. It follows analysis links in `progress/study.md` or uses the sole analysis manifest in the run. With multiple candidates it asks you to select the run-relative analysis directory with `--analysis simulations/<id>/analysis/<id>`. It checks declared run and simulation IDs, reads the listed analyzer exports and reports unresolved roles. The final PDF comes from a study link. The three figures come from the manifest. A partial mapping can be scored to see which checks have evidence. Review the mapping if the analyzer uses a new export format or a job has retries. Runner identity and token usage come from registration and session telemetry.

| Physics evidence | How the mapper uses it |
| --- | --- |
| Statistics CSV | Maps the path length, RMS sizes and particle count. The standard analyzer sidecar supplies units. The supported `history.csv` export carries units in the column names. |
| Normalized emittance in statistics | Scores both planes from this history when identified by normalized column names, OPALX column descriptions, or the supported analyzer manifest definition and unit conversion. Units such as mm mrad alone cannot distinguish geometric and normalized emittance. |
| Snapshot observables CSV | A particle-derived emittance history from successive dumps. It supplies the primary emittance checks when the statistics lack documented normalized emittance. When both are mapped and statistics are primary, the score reports the snapshot drift separately under `supplemental_checks`. These checks do not contribute to the physics or end-to-end verdict. |

For manual mappings, set `analysis_root` relative to the saved run. Entries under `files` are relative to that analysis directory. `columns.statistics` maps evaluator names to actual CSV headers. For example, map `emit_nx` to `emit_x_mm_mrad` only after verifying its definition. Map units by actual header in a `statistics_metadata` sidecar or in `units.statistics`. Supported length units are `m`, `cm` and `mm`. Normalized emittance supports `m`, `m rad` and `mm mrad`. Counts use `1`. The snapshot table uses `num_particles` and `emit_nx/y`. Its `emit_x/y` fields are geometric. A table with a `status` column must report `success` for every row.

The `emittance_source` field selects `statistics` or `snapshots` before the values are scored. A failing or incomplete selected history retains its verdict. Older mappings without this field use mapped snapshots when present and otherwise use statistics. DBA-COF continues to use its existing mapping format.

## FODO physics checks

| Metric | Calculation and reviewed acceptance |
| --- | --- |
| End of tracking | Compare the last exported statistics coordinate with 2 m. Allow 2 mm for discrete stepping. |
| Envelope through the cell | Interpolate each exported RMS size onto the independent reference grid from 0.002 to 1.998 m at 0.002 m intervals. Per plane, the RMS of the pointwise percentage residuals must be at most 3%. |
| Exit size | Compare sizes at the last common coordinate, using 2 m if the history extends just beyond the exit. Allow a 3% absolute relative error per plane. |
| Emittance conservation | For each plane, compute the largest absolute percentage change from the first row of the selected normalized-emittance history. Allow 0.5%. The JSON includes the baseline, peak location, value at the peak, and last sampled coordinate. |

The envelope targets represent the nominal matched Gaussian beam. Different random seeds give different measured sizes. The relative emittance check follows one sampled population through tracking and measures drift. A constant multiplicative error in all emittance values would require an absolute emittance check to detect.

The terminal output and JSON `physics_diagnostics` also report six measurements, two per plane. They carry no pass/fail thresholds. Initial normalized emittance uses the first sample of the scored emittance history if it is within 2 mm of the entrance. Its independent target is the matched geometric emittance multiplied by the reference proton momentum in units of mc at 250 MeV. Initial correlation uses the signed Pearson coefficient in the first statistics row and interpolates the matched linear-optics correlation to that station. The bundled profile stores the analytic correlations at 0 and 2 mm. In the paraxial model, transverse momentum and slope differ by a positive constant, so their correlations with position agree. Peak centroid is the maximum of the absolute transverse mean divided by the local centered RMS width through the cell. Its nominal target is zero. JSON retains the signed displacement in metres and its location. Missing columns are reported per measurement.

For future precise FODO prompts, request this machine-readable deliverable:

> Export the full measured OPALX statistics history with beam-analyzer. List the CSV and its units/column metadata in the final analysis manifest. Include path length, particle count, centered transverse RMS sizes, normalized RMS emittances, transverse centroids (`mean_x`, `mean_y`), and signed Pearson correlations Corr(x, px) and Corr(y, py) (`xpx`, `ypy`, dimensionless). Include the earliest recorded statistics row and its actual path coordinate.

The independently calibrated tracking bands were tested at 10,000 particles. The scorer requires finite, positive sizes and emittances, monotonic path coordinates, and coverage within the exit window. Statistics must start within 2 mm of the entrance and have gaps of at most 2 mm. The first dump and gaps between snapshots must be within 0.20 m, consistent with the requested dump cadence. These coverage rules prevent short or sparse exports from passing a full-cell comparison. Tolerances and coverage limits are configurable in the reference profile.

| Exit code | Meaning |
| --- | --- |
| 0 | All numerical checks passed. |
| 1 | All numerical checks could be evaluated and at least one exceeded tolerance. |
| 2 | At least one numerical check lacked usable evidence, or the invocation/configuration was invalid. Completed checks retain their own verdicts. |

Inspect the `delivery` section independently of `physics_verdict`. For example, a missing distribution figure is visible even when all the numerical checks pass.

## Reference and verification

The bundled `evaluator/references/fodo-precise.json` contains an independently computed hard-edge matched envelope from the one-cell input and `analytic_matched_model` in `opalx-simulations/FODO-no-spacecharge-1cell`. The profile records source hashes, repository revision and model parameters. It samples 1,001 equally spaced points, including the entrance and exit. The reviewed-v1 profiles retain the calibrated 3% envelope and 0.5% emittance limits. The frozen baseline records calibration evidence and its scope; deterministic vague-FODO derivation tolerances remain prescribed numerical checks. Use `--reference path/to/reviewed.json` when a revised FODO reference is available. The agent revision may be recorded per run and is independent of the reference revision.

For a sibling checkout of `opalx-simulations`, see `../opalx-simulations/FODO-no-spacecharge-1cell/for_benchmarking/README.md` for the reference workflow. Precise and vague FODO share one calibration batch of 30 cases at 10,000 particles each. Use 19 fitting seeds to estimate candidate tracking limits, 10 independent holdout seeds to evaluate them, and one deliberately mismatched control to check that the limits catch an optics error. Run `calibrate.py prepare runs/fodo-10000` from that reference directory to generate the decks and manifest. The separate `run` step launches OPALX sequentially, and `analyze` writes `runs/fodo-10000/report.json`.

Run the regression suite with `python3 -m unittest discover -s tests -v`. It exercises a known analytic curve, changed beam sizes and emittance, alternate column names and units, missing and incomplete evidence, and deterministic JSON.

## Attempt metrics and cohorts

Each score report (schema v2) represents one attempt. It contains physics checks, required deliverables, an operational end-to-end outcome, and resource measurements. The existing `score` exit codes still describe physics. Read `end_to_end.status` for workflow success. A cohort uses the list of attempted runs as its denominator.

### Score DBA-COF and a run with telemetry

From the evaluator directory, these commands produce the two score files used by the example cohort.

```bash
runs=../accelerator-agent/output
python3 -m evaluator score --run "$runs/dba-cof-20261112T132958Z" \
  --artifacts examples/dba-cof.json --json > dba-score.json

python3 -m evaluator score --run "$runs/fodo-no-spacecharge-precise-20261117T212000Z" \
  --artifacts examples/artifacts-212000Z.json \
  --telemetry "$runs/diagnostics/minimax-fodo-20261119-metrics.json" \
  --telemetry-session precise --json > fodo-score.json

python3 -m evaluator summarize examples/cohort.json
```

The DBA mapping selects the final nominal and displaced simulation IDs in the analyzer's comparison export and their two validated orbit exports. Scoring verifies convergence, stability, closure residuals, orbit agreement, the analyzer's same-orbit finding, fractional tunes folded to their principal phases, and the transverse one-turn map. The reference comes from the independent hard-edge six-cell ring in `opalx-simulations/dba-cof-1`. The profile contains source hashes and the transverse block of its slope map. The evaluator converts the exported mechanical map to slope coordinates using the design reference momentum and compares entries at a 1 m position scale. Closure errors must be strictly below 1e-7 m or 1e-7 p/(mc), and map errors strictly below 1e-6. The reviewed folded-tune tolerance is 1e-6. The independent map also resolves the oriented fractional tune through the sign of the position–slope transfer coefficient in each uncoupled plane. Both the principal and oriented comparisons appear in the score.

### Collect evidence after another run

In the mapping, `files` paths are relative to `analysis_root`. Use `run_files` for roles elsewhere in the run. `parser_chains` and `opalx_timings` also use run-relative paths. See [the DBA example](examples/dba-cof.json) for the multi-job layout.

| Measurement | Evidence and interpretation |
| --- | --- |
| Runner wall time | Elapsed seconds for the complete runner session, including waits within that session. Approval wait is a separate field when available. |
| OPALX time | Map each simulation job, including retries and refinements, to one backend log with `mainTimer ... Wall tot` or a serial `timing.dat`. The report retains each job and sums the mapped job durations. Jobs can overlap, so subtracting this sum from runner wall time can misstate agent time. |
| Usage | Supply an exported runner record via `--telemetry FILE`, or map `runner_record` inside the run. The scorer supports the Python-agent RunRecord, the named session in a MiniMax metrics audit, and the portable format below. Match the session to the attempt before mapping. Input, output, cached, reasoning and provider total tokens retain their own definitions. Partial per-request coverage yields an unknown total for that token category. |
| Architecture | Tool calls, tool errors and model requests/responses come from the runner when reported. Supply chronological `parser_chains`, one per logical input or seed. A parser repair is a subsequent parse with a changed input digest immediately after an unsuccessful parse. Revalidating identical bytes or refining a previously valid input contributes zero repairs. This metric covers parser repairs only. |
| End-to-end | Review the study record and set `workflow_status` to `completed`, `failed` or `cancelled`. Map `study_record`, the final PDF and the analysis manifest, plus the three requested figures for precise FODO. Success requires reviewed completion, a completed analysis manifest, passing physics checks and evidence of every required delivery. A known workflow, runner or physics failure yields `failed`. Incomplete evidence yields `unknown`. This is an operational rubric with artifact presence checks. Scientific interpretation and figure quality require review. |

For a runner with a different native export, create a small evaluator-owned telemetry JSON from the session totals. For example:

```json
{
  "format": "runner-metrics-v1",
  "wall_seconds": 120.4,
  "input_tokens": 10000,
  "output_tokens": 1200,
  "tool_calls": 18
}
```

Omit unavailable fields. A reported zero is preserved. The JSON report includes input hashes, the selected audit session when applicable, and diagnostics for invalid telemetry. An empty timing map or an empty list of parser chains declares zero jobs or attempts. Include every job/parse in the intended measurement scope when recording these totals.

### Compute an end-to-end rate

Use one unique `id` per independent attempt. It matches `attempt_id` in the score and defaults to the run directory name. Retries within a run count toward its resource usage. Paths to reports resolve relative to the cohort JSON. Register attempts that failed before producing outputs with a `failure_reason`. An attempt with no report or known disposition remains unknown.

```json
{
  "attempts": [
    {"id": "run-a", "report": "run-a-score.json"},
    {"id": "run-b", "runner": "Codex", "benchmark": "dba-cof", "failure_reason": "runner timed out"},
    {"id": "run-c"}
  ]
}
```

Run `python3 -m evaluator summarize cohort.json --json` for the per-attempt outcomes and summaries grouped by benchmark and runner. The confirmed rate is successes divided by **all listed attempts**. The possible rate also includes unknown attempts in the numerator, giving the upper bound if all are later confirmed successful. Resource means show their own count of measured attempts. A cohort of selected historical runs is a regression check. A reliability estimate requires an attempt roster that includes unsuccessful runs and records the agent revisions and runner configurations used.

## Register and measure a new comparison

For shared chats, bind each attempt to its benchmark turns using the commands below. A dedicated session also supports the older whole-session capture workflow. Register both attempts before starting the agents. Use the exact model identifiers, the same prompt file, the same reviewed agent commit and the same benchmark. Registration records the commit you supply and SHA-256 of the prompt bytes. You select the checkout and runner settings independently.

The following example assumes the shell is in the evaluator directory. Set `MODEL` to the exact runner model and `REVISION` to your chosen full accelerator-agent commit hash.

```bash
python3 -m evaluator register pilot.json --id fodo-codex-01 --runner Codex \
  --model "$MODEL" --agent-revision "$REVISION" --benchmark fodo-no-spacecharge-precise \
  --prompt ../accelerator-agent/benchmarks/fodo-no-spacecharge-precise/input-prompt.md
```

Repeat with a unique ID and the MiniMax runner and model. The roster includes both attempts immediately. The default report for each is `<id>.score.json` next to the roster.

### Freeze benchmark turns in a shared chat

After the benchmark finishes, run `map` once and use `sessions` to identify the turns. For the saved Codex example the following commands use its existing mapping:

```bash
run=../accelerator-agent/output/fodo-no-spacecharge-precise-20261120T101848Z
session=01a1f875-daa5-7be1-843b-3b73a47a6597
python3 -m evaluator sessions --run "$run" --runner codex --session-id "$session"
python3 -m evaluator bind --run "$run" --runner codex --session-id "$session" \
  --turn-id 01a1f876-75c7-7212-9c4f-5027fc666376
python3 -m evaluator score --run "$run" --artifacts "score-${run##*/}/artifacts.json"
```

Use `--runner minimax` for MiniMax. Omit `--session-id` from `sessions` to search local histories. Filter candidates with `--cwd` and `--since` (an ISO timestamp with offset). The listing includes IDs, start time, workspace, and whether the archived prompt or run name appears. Repeat `--turn-id` for additional benchmark turns. Without explicit turns, binding requires unique run-name, archived prompt and workspace evidence. Use explicit selection when the user message referred to a prompt file by path.

Binding writes an immutable aggregate and its selected evidence IDs to `artifacts.binding.json` beside the mapping. Use the same `--artifacts PATH` for bind and score if the mapping uses a custom path. Scoring picks up the binding automatically. To read it independently, use `python3 -m evaluator capture --binding PATH`. Later discussion can stay in the same session. For a registered attempt pass `--cohort pilot.json --id ATTEMPT` to bind and score; the roster reserves each runner/session/turn combination for a single attempt. Bind only completed or aborted work. MiniMax's message window is an estimate and can appear complete while a turn is running.

For selected turns, `wall_seconds` is the union of runner intervals (including waits within each interval). `attempt_elapsed_seconds` includes idle gaps between selected turns. Codex uses task lifecycle events. MiniMax uses each turn's first user and last assistant message. Codex extraction requires turn-attributed usage records. MiniMax requires turn IDs on usage rows. Whole-session captures remain available for older histories.

For both runners, `input_including_cache_tokens` compares total input volume. Codex input already includes cache hits. MiniMax includes reads and writes in this metric only when each selected row's raw provider breakdown reconciles to its total. Missing counters remain unknown. Reasoning tokens are reported separately as supplied by the runner. Request attempts and tool errors require explicit instrumentation.

To attribute approval wait, add `--approval-audit PATH` to bind. A complete `approval-events-v1` JSON object carries `session_id`, `complete: true`, offset-aware `start` and `end` timestamps covering the turns, and an `events` array. Each event has `request_id`, `type` (`requested` or `resolved`), and an offset-aware `timestamp`. The evaluator pairs the IDs, clips waits to selected intervals and merges overlaps. A complete empty event list yields zero. The historical MiniMax session audit with paired CET timestamps is also supported for a single turn with matching elapsed time. Without approval evidence the value is unavailable.

New mappings inventory identifiable Magnus execution IDs in the saved simulation records, including recorded retries. `mapped_simulations / identified_simulations` is timing coverage. `opalx_timed_subtotal_seconds` retains available durations if another job lacks a timer; the full sum requires coverage of the inventory. Queueing and retrieval are outside the simulator timer. Summed job durations may overlap. Historical manual mappings treat their declared job list as the measurement scope.

### Capture a dedicated session

After completion, capture the selected session once. Substitute the IDs saved from the actual runner sessions.

```bash
python3 -m evaluator capture --runner codex --id fodo-codex-01 \
  --session-id "$CODEX_SESSION_ID" --output codex-usage.json
python3 -m evaluator capture --runner minimax --id fodo-minimax-01 \
  --session-id "$MINIMAX_SESSION_ID" --output minimax-usage.json
```

Generate a FODO mapping or adapt the DBA example after the run, then set `session_id` to the ID verified for that run. A mapped `run_prompt` enables comparison of the archived prompt bytes with the registered hash. In a registered score, the scorer validates any supplied telemetry attempt ID, mapped session ID, runner, observed model and observed Git commit against the corresponding declared fields. It records source provenance alongside the metrics.

```bash
python3 -m evaluator score --run "$SAVED_RUN" --artifacts my-artifacts.json \
  --cohort pilot.json --id fodo-codex-01 --telemetry codex-usage.json --save
python3 -m evaluator summarize pilot.json --json
```

Repeat scoring for the MiniMax run. If an attempt ends before there are scientific results, record the failure and any available usage with `python3 -m evaluator fail pilot.json --id fodo-minimax-01 --reason "timed out" --telemetry minimax-usage.json`. Omit the telemetry flag when the runner produced no usage. Capture and registered report writes create new files. The roster accepts repeated identical registrations and rejects conflicting IDs or report paths.

### What the capture commands read

| Source | Selection and accounting |
| --- | --- |
| Codex CLI rollout JSONL | Looks up the exact session UUID in the local Codex sessions and archived_sessions directories. Override with `--source /path/to/rollout.jsonl`. Verifies the embedded session ID. Uses the final thread cumulative counters, with a fallback to unique response usage when only per-response records exist. Reports cached input and reasoning output as breakdowns of the provider counters. Codex's reported total already includes input and output. |
| MiniMax local SQLite | Opens `~/.minimax/v2/sqlite/runtime-state.sqlite` read-only in one transaction. Override with `--source /path/to/runtime-state.sqlite`. Selects token rows by exact session ID, sums available provider counters, and reads message metadata for elapsed time and tool calls. Missing token categories remain unknown. The existing audit importer also supports separately recorded approval waits. |
   
Both captures emit the supported `runner-metrics-v1` format. Token counts cover the selected session. An independently logged guardian, child agent, or unrelated earlier turn would change the scope of a comparison. Use a dedicated session and document auxiliary sessions separately. Codex elapsed time runs from the first recorded task start to the final task completion or abort. MiniMax elapsed time spans the first user message through the last assistant message. Capture after the run finishes. The extracted files contain aggregate metrics and source identifiers. Provider cache accounting differs, so the two input columns require the cache-read fields for interpretation.

For a historical replay, the Codex run ending in `211012Z` uses session `01a1eb56-d88c-7c73-8acc-909fa393ab6f`. The MiniMax run ending in `212000Z` uses `mvs_5fc9048778ed4568b72d3d001c875193`. Using the run directory name as `capture --id` lets you score these existing examples directly without registration.
