# Accelerator run evaluator

Launch accelerator-agent benchmarks in Linux Bubblewrap and score saved results
against independent physics references. Supported benchmarks: precise FODO,
vague FODO, electron DBA closed orbit, and proton DBA tune matching.

## Install

Scoring and archive restoration require Python 3.10+ and the standard library.
Run commands from this checkout:

```bash
python3 -m evaluator --help
# Optional installed command in a virtual environment:
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
```

Dataframe export additionally needs pandas:

```bash
python -m pip install -r results/requirements.txt
python3 results/collect.py --excel
```

See [results/README.md](results/README.md) for tables and Python examples.
Open `results/data/benchmark-overview.xlsx` for the filtered Excel overview, or
`results/data/runs.csv` for the complete one-row-per-run dataframe.

## Published benchmark runs

The [dataset](benchmark-runs/README.md) contains 40 scored runs: five per benchmark
for each runner, with scores, mappings, telemetry, reviews and lossless raw-data
archives. Authentication files, runner caches and installed runtimes are excluded.
All retained runs pass the current physics criteria; some have incomplete workflow
or reporting evidence. This capability sample does not estimate infrastructure reliability.
FODO physics uses revision 2, with a 5% absolute normalized-emittance limit
independently calibrated at 10,000 particles. Current scores are registered in each cohort;
see [scoring definitions and limitations](docs/scoring.md).

```bash
python3 results/archive_benchmarks.py verify
python3 results/archive_benchmarks.py restore --id fodo-precise-codex-01
```

Restore all runs by omitting `--id`. Existing matching files are skipped; differing
files are preserved and reported as errors. Archives are split below GitHub's file
limit and need no Git LFS. Allow approximately 1.5 GB for restored raw evidence.

To reproduce all 20 current FODO scores, restore the full dataset and materialize
the reviewed evidence:

```bash
python3 results/archive_benchmarks.py restore
python3 results/rescore_fodo.py
python3 results/collect.py --excel
```

For the 20 DBA reports, use `python3 results/rescore_dba.py` after restoration.
Both commands use saved telemetry and make no model or simulation calls. The current
reports and mappings sit beside their runs; earlier versions are in Git history.

Score exit codes are 0 (physics passes), 1 (physics fails), and 2 (unscorable/error).
`end_to_end.status` separately includes workflow completion and required deliverables.

## Launch a new attempt

Use Linux or WSL2 with working user/PID namespaces, Python 3.12, Git, `uv`, CA
certificates and Bubblewrap. On Ubuntu:

```bash
sudo apt install bubblewrap git ca-certificates python3.12 python3.12-venv
```

Install `uv` in the active environment (`python -m pip install uv`).
Install the intended Codex or MCode CLI version and authenticate it on the host.
Authenticate Magnus and configure the intended OPALX blueprints. A benchmark-scoped
backend account avoids exposing unrelated remote jobs. No Docker socket is mounted.

Register the prompt, model and committed accelerator-agent revision before launch:

```bash
agent=../accelerator-agent
benchmark=fodo-no-spacecharge-precise
prompt="$agent/benchmarks/$benchmark/input-prompt.md"
cohort=pilots/fodo/cohort.json
id=fodo-codex-01
model=gpt-6.2-sol
mkdir -p pilots/fodo

python3 -m evaluator register "$cohort" --id "$id" --runner codex --model "$model" \
  --agent "$agent" --agent-revision "$(git -C "$agent" rev-parse HEAD)" \
  --benchmark "$benchmark" --prompt "$prompt"
python3 -m evaluator prepare "$cohort" --id "$id" --agent "$agent" --prompt "$prompt"
```

`prepare` installs the locked runtime and prints a preflight command with its JSON
configuration. Run that command, adding `--check-network`. After it passes, repeat
without `--preflight` to start the timed attempt. For MiniMax, use a new ID,
`--runner minimax`, and the exact installed model ID. DBA lattice's committed
`cell.json` and `theory.md` are registered and staged automatically.

Use a fresh session per attempt. Launching consumes the ID; register a new ID after
failure. Outputs are saved in `benchmark-runs/ID/` beside the cohort, including
`output/RUN/`, `launch.json`, `sandbox.json` and runner logs.

[Runner configuration](docs/launch.md) covers full tool permission, nested Codex
sandboxing, MiniMax credentials/timeouts/retries and custom commands. The
[published baseline](baselines/official-20261124/README.md) records tested versions.

## Map, capture and score

After a run finishes, use the actual run path and native session ID from `launch.json`:

```bash
python3 -m evaluator map --run "$run" --benchmark "$benchmark" \
  --output "$attempt/artifacts.json" --workflow-status completed
python3 -m evaluator capture --runner codex --id "$id" --session-id "$session" \
  --source "$native_log" --output "$attempt/usage.json"
```

Use `--runner minimax` and its native SQLite file for MiniMax. Review the study
before declaring it completed. Review `artifacts.json`, complete missing roles,
parser chains and job timings, then save a separate `artifacts.reviewed.json`.
A mapping declares evidence locations; it does not establish scientific correctness.

```bash
python3 -m evaluator score --cohort "$cohort" --id "$id" --run "$run" \
  --artifacts "$attempt/artifacts.reviewed.json" --telemetry "$attempt/usage.json" --save
python3 -m evaluator summarize "$cohort"
```

Use `fail` for an attempt that ended before scoring. `sessions` and `bind` support
selecting benchmark turns from a shared chat; see their `--help`. Missing telemetry
stays unknown. See [scoring and metrics](docs/scoring.md) for interpretation.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Pandas enables the optional results tests. Bubblewrap/native-runner smoke checks
skip when their prerequisites are unavailable. No LLM call or Magnus job is required.
