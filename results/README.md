# Benchmark results tables

`collect.py` reads the registered, saved scores from the official and capability
cohorts. It exports pandas dataframes and CSV files for the 40 scored runs: five
per benchmark for Codex and five for MiniMax. It includes physics failures,
unscorable physics and unknown end-to-end outcomes. It never launches an agent,
maps artifacts or recalculates a score.

## Generate the tables

The existing reference-analysis environment already has pandas and NumPy. From
the evaluator checkout:

```bash
cd "$HOME/semester-project/evaluator"
py="$HOME/semester-project/opalx-simulations/.venv/bin/python"
"$py" results/collect.py
```

Alternatively, use an analysis environment with
`python -m pip install -r results/requirements.txt`. This optional dependency does
not affect evaluator launching or scoring, which remain standard-library-only.

The script writes `results/data/`. Repeating the command replaces only its derived
tables and manifest. Saved scores and scientific outputs remain unchanged. The
default cohorts are `benchmark-runs/official-20261124/cohort.json` and
`benchmark-runs/capability-20261125/cohort.json`. Select different cohorts with
repeatable `--cohort PATH` arguments, and an export directory with `--output PATH`.
Only reports named in the registrations are read; provisional and orphan scores
are ignored. Excluded attempts and registrations without a saved score are skipped
entirely. No tables for these attempts are generated; earlier `exclusions.csv` and
`unscored.csv` exports are removed when collecting again.
Conflicting registrations, reused sessions and changed telemetry
captures cause an error.

| CSV / dataframe key | Contents |
| --- | --- |
| `runs` | One row per scored attempt: model, benchmark, provenance, every saved resource metric, launcher metadata, outcomes, check counts, delivery statuses and review text. |
| `codex`, `minimax` | Model-specific subsets of `runs`, with the same columns. |
| `checks` | One row per primary or supplemental physics check, including measured value, reference, units, tolerance, verdict and additional check details. `scope` distinguishes the two kinds; `observed_numeric` and `reference_numeric` provide numeric-only plotting columns. |
| `physics_diagnostics` | Correlation, centroid and other saved diagnostics that do not determine the physics verdict. |
| `opalx_jobs` | Available per-job simulator wall times. Missing timers are not invented. |
| `delivery` | Required-deliverable statuses, including missing reports. |
| `simulation_trials` | Saved reviewed COF trials: stability, convergence, settings, coordinates, residuals and tunes where recorded. |
| `audit_records` | Details from per-attempt scoring audits and simulation-trial inventories, including parser records and inputs. |

Join tables on **`cohort` and `attempt_id` together**. Nested dictionaries are
flattened using `__`; lists inside cells are JSON in CSV exports. Blank numeric
cells represent missing values, while measured zeros remain zero. `manifest.json`
records input hashes, collection time, pandas version, collector hash and output
row counts/hashes. Generated tables are ignored by Git; the collector and this
documentation can be committed without the private run data.

## Use the dataframes in Python or a VS Code notebook

Run Python/Jupyter from the evaluator checkout and select the interpreter above:

```python
from results.collect import collect

tables, manifest = collect()
runs = tables["runs"]
codex = tables["codex"]
minimax = tables["minimax"]
checks = tables["checks"]

# Both models together, grouped by benchmark; no physics-based selection.
timing = runs.groupby(["benchmark", "runner", "model"]).agg(
    runs=("attempt_id", "size"),
    timed_runs=("launcher_wall_seconds", "count"),
    median_seconds=("launcher_wall_seconds", "median"),
    mean_seconds=("launcher_wall_seconds", "mean"),
)
print(timing)

# Example: compare the recorded horizontal envelope RMS errors.
envelope = checks.loc[
    (checks["scope"] == "primary") &
    (checks["check"] == "envelope_curve_x"),
    ["cohort", "attempt_id", "benchmark", "runner", "observed_numeric", "unit", "verdict"],
]

# A numeric NumPy array, if needed. Unknown values become NaN.
numeric = runs[["launcher_wall_seconds", "output_tokens"]].to_numpy(
    dtype=float, na_value=float("nan")
)
```

Existing exports can also be loaded with
`pd.read_csv("results/data/minimax.csv")`. The in-memory `collect()` function
preserves pandas nullable types directly. CSVs do not carry a dtype schema;
numeric blanks become NaN when read normally.

## Interpretation

- `wall_seconds` is native runner timing. `launcher_wall_seconds` is the separate
  launcher measurement, including its setup boundary and retry waits. Neither is
  substituted for the other. The launcher clock stops when the process exits.
- Original token counters retain their native meanings. Codex `input_tokens`
  includes cache reads; MiniMax's captured `input_tokens` excludes cache reads.
  The derived `input_tokens_uncached` and `input_tokens_with_cache_read` align
  these two known accounting formats. Cache-write and reasoning counters remain
  separate; do not add them blindly to provider totals. Unknown accounting gives
  missing derived values. Tokenizers and providers still differ.
- `usage_incomplete` preserves MiniMax's explicit final-event flag: true means
  recorded counters are partial, false means the runner reports complete usage,
  and blank means no explicit flag. A blank flag does not establish completeness.
  Read `usage_coverage_notes` and `metrics_diagnostics`. Do not present partial
  counters as complete token totals or silently compare a selected subset.
- `opalx_job_seconds_sum` is a complete mapped sum only when coverage permits;
  `opalx_timed_subtotal_seconds` may be a partial sum. Job wall times exclude
  unmeasured queue/submission/download waits and are not an exclusive component
  that can automatically be subtracted from runner wall time.
- Parser attempts/repairs follow the scorer's definition. Parser success does
  not imply a stable closed orbit. `saved_cof_result_count` counts preserved COF
  result records, including nominal/displaced starts; it is not a rerun or Newton
  iteration count. The trial table, audit scope and short scoring reviews explain
  solver refinements and other qualitative issues without inferring missing trials.
- Physics verdicts and end-to-end statuses are separate. Missing-report ambiguity
  and incomplete evidence remain visible. The physics policy is provisional,
  especially for vague FODO. After revised scores are explicitly saved, rerun the
  collector; reference and score hashes identify the versions used.
- The selected capability sample excludes infrastructure failures. It supports
  comparison of the retained runs, not a claim about overall service reliability.
  Historical exclusion records remain in the original cohorts for provenance;
  they are not collected into the results tables.

## Tests

```bash
python3 -m unittest discover -s tests -p test_results.py -v
```

See [the published dataset](../benchmark-runs/README.md) for restoring raw runs and
selected-session native telemetry.
