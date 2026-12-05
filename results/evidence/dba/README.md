# DBA scoring and reviewed evidence

Current reports are the files registered in the two benchmark cohorts. Their
`scoring_revision` is `dba-cof-physics-v2` or `dba-lattice-physics-v4`. COF has six primary metric categories; lattice has
seven, including canonical matrix accuracy. The [v4 comparison](../dba-lattice-v4/README.md)
preserves the earlier results and records the ten-run update. Dispersion and baseline
parameter consistency are diagnostic only.
Per-case/plane measurements remain nested within the categories.

| Benchmark | Runner | Original physics passes | Revised physics passes |
| --- | --- | ---: | ---: |
| DBA COF | Codex | 3/5 | 5/5 |
| DBA COF | MiniMax | 5/5 | 5/5 |
| DBA lattice | Codex | 5/5 | 5/5 |
| DBA lattice | MiniMax | 5/5 | 5/5 |

## Changed verdicts

Only DBA COF Codex-01 and Codex-03 change from fail to pass. Their normalized
mechanical momentum residuals exceeded 1e-7, but dividing by the electron design
momentum gives angular residuals near 1.10 nrad. The new dimensionless maxima
are dominated by positions near 8.07 nm, safely below the prescribed limit.

| Attempt | Maximum dimensionless closure | Seed agreement | End-to-end after rescoring |
| --- | ---: | ---: | --- |
| dba-cof-codex-01 | 8.065968e-9 | 8.847052e-9 | success |
| dba-cof-codex-03 | 8.069308e-9 | 8.846560e-9 | unknown: final report unmapped |

These benchmark runs did not determine the threshold. The
[independent validation](../../../baselines/dba-physics-v2/README.md) uses six
electron and two proton calibration cases. Completion policy, delivery,
resource metrics and raw results are unchanged. End-to-end
outcomes only change where the revised physics verdict removes a failure.
All ten lattice runs still have unknown end-to-end outcomes; passing physics does
not resolve their reporting or workflow evidence gaps.

## Reproduce

```bash
python3 results/archive_benchmarks.py restore
python3 baselines/dba-physics-v2/calibrate.py --output /tmp/dba-calibration.json
python3 results/rescore_dba.py
python3 results/collect.py --excel
```

The rescorer needs a Git checkout containing commit
`2c0e52e272596a25b730ce7f635bf56563c73792`. `sources.json` pins the original
reports and mappings at that commit, plus the current reviewed mappings. These
extend the original mappings only with a source-hashed input-repair review;
all scientific evidence roles are preserved. Every historical
physics/telemetry/delivery/outcome is replayed before writing current scores;
resource metrics and delivery must remain identical. The only added workflow
metrics are the eight existing reviewed input-repair counts; see the
[20-run audit](input-repairs/README.md). FODO reports are checked
for byte-for-byte preservation. No model calls or simulations are made.

`comparison.json` records all 20 comparisons and original failed checks.
`verdict-comparison.csv` is the same verdict comparison in Excel-readable form.
The raw archives, original calibration reports and historical scoring profiles
are retained; original score reports are accessible through the pinned Git history.
