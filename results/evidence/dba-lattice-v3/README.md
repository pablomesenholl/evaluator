# DBA tune-matching physics revision 3

Historical revision: current scores use [revision 4](../dba-lattice-v4/README.md).

All ten retained DBA lattice runs were scored with `dba-lattice-physics-v3`. **Physics remains
pass for 5/5 Codex and 5/5 MiniMax runs; no verdict changes.** Reporting and
end-to-end classifications are unchanged and remain a separate issue.

Changes from v2:

- Prescribed baseline LD/g agreement remains a diagnostic consistency check,
  rather than a primary physics criterion.
- Baseline analytical full tunes are compared directly with the independent
  reference; parameter-based baseline tune recomputation is no longer scored.
- A seventh primary category compares both full canonical 6×6 one-turn maps in
  dimensionless coordinates, with E_M ≤ 1e-8. The baseline uses the prescribed
  lattice; the matched map is independently built from the reported LD/g.
- Matched bounds/stability/reported and independent tunes, geometry,
  symplecticity, COF validity, native full-tune checks and dispersion diagnostic
  retain their prior definitions. Workflow/resource metrics are unchanged.

The [independent tolerance validation](../../../baselines/dba-lattice-physics-v3/README.md)
uses archived references and matrix-exponential/composition checks, without agent
results. Across the ten runs, baseline matrix errors are 1.841e-10–1.180e-9 and
matched errors are 1.874e-10–1.202e-9, below the independently fixed threshold.

`comparison.json` and `verdict-comparison.csv` record every v2/v3 verdict and both
matrix errors. `sources.json` pins all ten previous reports at Git commit
`dc6e70b`; the original v2 reports remain accessible in history. The frozen profile
is `evaluator/references/historical/dba-lattice-v2.json`; the v2 scorer is unchanged.

```bash
python3 results/archive_benchmarks.py restore
../opalx-simulations/.venv/bin/python baselines/dba-lattice-physics-v3/calibrate.py
python3 results/rescore_dba.py
../opalx-simulations/.venv/bin/python results/collect.py --excel
../opalx-simulations/.venv/bin/python results/figures/make_figures.py
```

The rescorer verifies the historical v1 and v2 reports before writing current
scores. Original agent artifacts and reviewed mappings are unchanged. Existing
results tables expose both matrix measurements and baseline consistency details.
The plotted physical-accuracy quantity remains the native full-tune error; its
values, the timing/token values and workflow table do not change in this revision.

The comparison validates the selected analytical maps at the archived entrance
section and coordinate convention. The fixed machine assumptions are not an
exhaustive independent audit of all settings in every OPALX input deck.
