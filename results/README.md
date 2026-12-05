# Benchmark results

The dataset contains 40 scored executions: five per benchmark and runner. The collector
does not filter by physics or end-to-end verdict. Excluded infrastructure failures
and unscored attempts are omitted. Each cohort's `report` field identifies
the current score. The collector reads these reports without rescoring.

## Open the overview

From the evaluator checkout, use an environment with the analysis dependencies:

```bash
python -m pip install -r results/requirements.txt
python results/collect.py --excel
```

The existing `../opalx-simulations/.venv/bin/python` environment also works.

Open **`results/data/benchmark-overview.xlsx`** in Excel. The **Overview** sheet
contains one row per run, including physics checks, timing, tokens, simulation and
repair counts, deliverables and provenance. Filter by runner or benchmark. Detailed
metadata columns are grouped and initially hidden; expand them with Excel's `+`
controls. Additional sheets show physics checks, detailed DBA measurements, input repairs and metric notes.

**`results/data/runs.csv`** contains the same complete dataframe. CSVs use UTF-8
BOM; if Excel puts everything in one column, import with the comma delimiter.
Missing values are blank; measured zeros remain zero.

Generated files are reproducible exports and are ignored by Git. Repeating the
command replaces these exports, not source scores. `--cohort PATH` selects another
cohort (repeat to combine); `--output PATH` selects an export directory.
Without `--excel`, only CSVs are written and any stale workbook is removed.

| Dataframe / CSV | Contents |
| --- | --- |
| `runs` | Complete overview, with primary `physics__…`, supplemental `supplemental__…` and diagnostic `diagnostic__…` columns |
| `codex`, `minimax` | Model-specific subsets with the same columns |
| `checks` | Detailed primary and supplemental checks; relative errors are percentages |
| `physics_measurements` | DBA per-plane, per-seed and per-lattice values, grouped by `category` and `scope` |
| `physics_diagnostics` | Diagnostics that do not determine physics success |
| `opalx_jobs` | Available per-job simulator wall times |
| `delivery` | Required-deliverable statuses |
| `simulation_trials`, `audit_records` | Preserved COF trials and scientific audits |
| `input_repairs` | Reviewed lattice-input repairs beyond parser repairs |

Join tables using **`cohort` and `attempt_id` together**. Lists/dictionaries in
CSV cells are JSON. `manifest.json` records input/output hashes, row counts and
collector version information.

## Use pandas

```python
from results.collect import collect

tables, manifest = collect()
runs = tables["runs"]
minimax = tables["minimax"]
codex = tables["codex"]

print(runs.groupby(["benchmark", "runner"]).agg(
    attempts=("attempt_id", "size"),
    median_seconds=("launcher_wall_seconds", "median"),
))
```

## Read the metrics

- `wall_seconds` is native runner timing; `launcher_wall_seconds` is measured
  separately and includes retry waits. OPALX sums exclude unmeasured queue/transfer
  waits. `opalx_timed_subtotal_seconds` can be partial.
- Native token definitions differ: Codex input includes cache reads, MiniMax input
  excludes them. The aligned `input_tokens_uncached` and
  `input_tokens_with_cache_read` columns account for this distinction. Preserve
  partial-usage flags and coverage notes; blank is not proof of complete usage.
- `identified_simulations` counts distinct tracking execution jobs, including failed
  jobs. `mapped_simulations` counts jobs with usable timers. Parse-only jobs do not
  count as tracking executions.
- Total lattice-input repairs = parser repairs + other validation-layer repairs.
  Runtime-detected repairs are a subset, not an extra summand. All 20 FODO runs
  have reviewed counts: seven parser repairs and three additional layer-2 repairs,
  affecting seven runs. All 20 DBA runs are also reviewed: one parser repair and
  three additional layer-2 repairs, affecting four runs. Numerical refinements
  remain separate; see the [DBA repair audit](evidence/dba/input-repairs/README.md).
- Physics and end-to-end success are separate. FODO uses physics revision 2;
  all 20 FODO runs pass both. DBA COF v2 has six primary categories;
  DBA lattice v4 has seven, including canonical matrix accuracy. Dispersion,
  baseline parameter consistency and reported matched tunes are diagnostic only. All 20 DBA runs pass physics, while reporting
  ambiguities remain visible in end-to-end outcomes and reviews.
  Check coverage flags before comparing continuous errors from partial histories.

[Scoring definitions](../docs/scoring.md) explain the physics criteria and
limitations. [Dataset instructions](../benchmark-runs/README.md) cover restoring
raw evidence. To recompute FODO scores after restoration:

```bash
python3 results/rescore_fodo.py
```

Use `--extract-analytical` with NumPy to reproduce the nine full-cell analytical
exports too. These operations do not launch agents or simulations.

To reproduce the DBA revisions after restoration (requires the published Git history):

```bash
python3 results/rescore_dba.py
```

DBA category aggregates use `physics__CATEGORY__observed`; detailed values use
`physics__CATEGORY__MEASUREMENT__observed` in the same `runs` dataframe. The
`physics_measurements` table and **Physics measurements** workbook sheet provide
the corresponding long-form data. Signed full-tune differences have unit
`turns/turn`, not percent. Numerical category maxima with `complete_evidence=false`
are incomplete lower bounds, not accepted full measurements. See the
[original/revised verdict comparison](evidence/dba/README.md).
