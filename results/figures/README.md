# Benchmark result figures

Three figures and a workflow table use all 40 retained runs from the current registered scores: five
per benchmark/model, regardless of physics or workflow verdict. The script calls
`results.collect.collect()` directly; it does not rescore or alter source evidence.

## Reproduce

From the evaluator checkout, the existing reference-analysis environment works:

```bash
../opalx-simulations/.venv/bin/python results/figures/make_figures.py
```

Alternatively, in an analysis environment:

```bash
python -m pip install -r results/figures/requirements.txt
python results/figures/make_figures.py
```

Use `--output DIRECTORY` to write elsewhere. No model calls, simulations or raw
archive restoration are needed when the published metadata/logs are present.
Figures are vector PDFs with embedded TrueType fonts and 400 dpi PNG previews.
All are 7.2 inches wide for `figure*` / `width=\textwidth` in a two-column report.
Serif DejaVu typography, math fonts, blue/orange colours, thin axes and light grids
follow the independent FODO analytical and DBA periodic-optics/tune-matching plots
in `opalx-simulations`. Codex (`gpt-6.2-sol`) is blue/circles;
MiniMax (`MiniMax-M3.1-Flash`) is orange/diamonds (squares rotated by 45 degrees).

DBA lattice reports use `dba-lattice-physics-v3`; other benchmark scoring
revisions are unchanged. The plotted native tune metric retains its definition.

## Figures and definitions

| File stem | Definition |
| --- | --- |
| `wall_time` | Grouped point-range plot of native runner `wall_seconds / 60`, in minutes, with a logarithmic y axis. Launcher timing is retained separately in the data; it is not substituted. |
| `token_consumption` | Two vertically stacked logarithmic point-range plots with a shared benchmark axis: runtime-recorded input **including cache reads**, in millions; runtime-recorded output, in thousands. Uses evaluator `input_tokens_with_cache_read`: Codex inclusive input; MiniMax uncached input plus cache reads. |
| `physical_accuracy` | Per-run maxima: (a) FODO numerical envelope RMS error across x/y, in percent; (b) maximum absolute normalized-emittance error across x/y, in percent; (c) DBA COF dimensionless closure residual across the two starts; (d) absolute DBA lattice native full-tune target error across x/y. |
| `workflow_robustness.csv` / `.tex` | Eight rows, one per benchmark/model: total native parser failures; runs requiring lattice input repair out of five; total lattice input repair iterations; arithmetic mean number of simulation executions. |

Wall-time and token point-ranges summarize all five retained runs in each
benchmark/model group:

- White-filled, dark-outlined model marker: median (50th percentile). The larger
  contrasting marker remains visible against the coloured IQR line.
- Thick vertical line: interquartile range, from the 25th to the 75th percentile.
- Thin capped whiskers: minimum and maximum observed values, including outliers.

Statistics are calculated in the original units using NumPy's linear percentile
method, then converted to display units and shown on logarithmic axes. With five
runs, the quartiles are the second and fourth sorted observations and the median
is the third. The whiskers show **observed run-to-run variability, not confidence
intervals or measurement uncertainties**; they do not use the 1.5-IQR rule. No
individual scatter points or means are displayed in these two figures. Physics
panels retain their individual run measurements.

Physics limits are read from the saved checks: envelope ≤3%, emittance ≤5%,
closure <1e-7 and native full-tune error ≤1e-3. Dashed lines mark these limits.
The DBA panels use log axes; FODO panels use linear axes. The current physical
errors contain no exact zeros. If zeros occur, the log helper keeps them at zero
using an explicitly labelled symlog linear core; it never inserts pseudocounts.

## Workflow table

The CSV stores the number of runs requiring repair and its denominator
(`retained_runs`) in separate numeric columns. A run requires repair when its
reviewed total lattice-input repair count is positive. Totals include parser
repairs and confirmed additional validation-layer corrections; runtime-detected
repairs are already included. Numerical refinements are excluded from repairs.
Mean execution counts include failed jobs, refinements and diagnostic controls;
parse-only jobs are excluded. One execution job may contain several COF solves.
Missing or unaudited counts cause table generation to stop rather than treating
them as zero or presenting partial totals. Means are shown to one decimal, exact
for five-run groups of integer execution counts.

The LaTeX export contains a full-width `table*` with a caption and label. Include
it from a two-column report with:

```latex
% In the preamble:
\usepackage{booktabs}
% In the results section (adjust the path):
\input{workflow_robustness.tex}
```

The old workflow PDF/PNG is removed when regenerating into an existing output
directory; the CSV/LaTeX table replaces that figure.

## Missingness and interpretation

- **MiniMax flagged nine runs containing context compaction; additional
  compaction overhead could not be quantified separately.** These are all five
  vague-FODO runs, precise-FODO-03, and DBA COF-06/07/08. All 20 MiniMax totals
  match the native runtime's reported counters. Token summaries include every run
  and use uniform white-filled, dark-outlined median markers. Original
  `usage_incomplete` flags and the existing
  derived `token_completeness` labels remain in `plotted_runs.csv` and provenance;
  they are not visual categories or independent completeness certifications.
  The other eleven MiniMax flags are false; all 20 Codex flags are absent. No
  missing measurement is treated as zero. For the report caption/methodology:

  > Token consumption denotes runtime-recorded input tokens, including cache
  > reads, and output tokens. MiniMax flagged nine runs containing context
  > compaction; additional compaction overhead could not be quantified separately.
- **All 40 total input-repair counts are reviewed**, including explicit zeros.
  The [DBA audit](../evidence/dba/input-repairs/README.md) adds one parser repair
  and three structural/semantic corrections across four DBA runs. Numerical
  refinements and output-filename reruns contribute to simulation executions,
  but do not count as lattice input defect repairs.
- Wall time, recorded token counts, parser failures and execution counts are
  available for all 40 runs; all 60 applicable per-run physical-error values are
  available. Native and launcher timing have different boundaries and unresolved
  discrepancies for some MiniMax runs. Long waits/outliers are retained.
- Input counts include cache reads and repeated contexts, not unique prompt tokens
  or monetary cost. Providers use different tokenizers. Five retained executions
  per group support descriptive comparisons, not population-level confidence
  claims. The sample excludes earlier infrastructure failures.
- FODO envelope comparisons use each run's recorded cell overlap without
  extrapolation; covered fractions are saved with the data. One reviewed run uses
  snapshots for emittance. The 5% emittance calibration was at 10,000 particles
  and does not establish statistical coverage for every allowed vague population.

`plotted_runs.csv` contains all 40 IDs and the plotted quantities; blanks are
missing or inapplicable. `group_summary.csv` records statistics and availability
for applicable metrics only. Its existing `whisker_low` / `whisker_high` columns
retain their Tukey (1.5-IQR) definitions and are not used by the point-range plots;
the observed minimum/maximum are computed directly from the run measurements.
`provenance.json` records source hashes, script hash,
software versions, thresholds, completeness counts and any unaudited IDs
(currently none).
