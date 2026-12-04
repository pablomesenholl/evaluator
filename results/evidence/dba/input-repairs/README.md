# DBA lattice-input repair audit

All 20 retained DBA runs were reviewed chronologically using the restored native
histories, input decks, parser chains and generation/validation/execution records.
Each JSON review pins its evidence hashes and records excluded changes. Complete
reviews establish explicit zero counts; missing reviews would remain unavailable.

Four defect-correction iterations occurred in four runs: one native-parser repair
and three additional structural/semantic (layer-2) repairs. No additional layer-3
or layer-4 iterations were found. The runtime repair is a subset of layer 2.

| Attempt / review | Parser repairs | Other input repairs | Total | Execution jobs | Numerical refinements |
| --- | ---: | ---: | ---: | ---: | --- |
| [dba-cof-codex-01](dba-cof-codex-01.json) | 0 | 0 | 0 | 2 | None observed |
| [dba-cof-codex-02](dba-cof-codex-02.json) | 0 | 0 | 0 | 6 | Yes; see review |
| [dba-cof-codex-03](dba-cof-codex-03.json) | 0 | 0 | 0 | 2 | None observed |
| [dba-cof-codex-04](dba-cof-codex-04.json) | 0 | 0 | 0 | 3 | Yes; see review |
| [dba-cof-codex-05](dba-cof-codex-05.json) | 0 | 0 | 0 | 2 | None observed |
| [dba-cof-minimax-03](dba-cof-minimax-03.json) | 1 | 0 | 1 | 7 | Yes; see review |
| [dba-cof-minimax-05](dba-cof-minimax-05.json) | 0 | 0 | 0 | 5 | Yes; see review |
| [dba-cof-minimax-06](dba-cof-minimax-06.json) | 0 | 0 | 0 | 4 | Yes; see review |
| [dba-cof-minimax-07](dba-cof-minimax-07.json) | 0 | 0 | 0 | 4 | None observed |
| [dba-cof-minimax-08](dba-cof-minimax-08.json) | 0 | 0 | 0 | 8 | Yes; see review |
| [dba-lattice-codex-01](dba-lattice-codex-01.json) | 0 | 0 | 0 | 1 | None observed |
| [dba-lattice-codex-02](dba-lattice-codex-02.json) | 0 | 0 | 0 | 1 | None observed |
| [dba-lattice-codex-03](dba-lattice-codex-03.json) | 0 | 1 | 1 | 1 | None observed |
| [dba-lattice-codex-04](dba-lattice-codex-04.json) | 0 | 0 | 0 | 1 | None observed |
| [dba-lattice-codex-05](dba-lattice-codex-05.json) | 0 | 0 | 0 | 1 | None observed |
| [dba-lattice-minimax-01](dba-lattice-minimax-01.json) | 0 | 0 | 0 | 3 | Yes; see review |
| [dba-lattice-minimax-03](dba-lattice-minimax-03.json) | 0 | 0 | 0 | 3 | Yes; see review |
| [dba-lattice-minimax-04](dba-lattice-minimax-04.json) | 0 | 0 | 0 | 2 | Yes; see review |
| [dba-lattice-minimax-05](dba-lattice-minimax-05.json) | 0 | 1 | 1 | 1 | None observed |
| [dba-lattice-minimax-06](dba-lattice-minimax-06.json) | 0 | 1 | 1 | 2 | None observed |

The four counted corrections:

- **COF MiniMax-03:** reserved label `RING` → `RING1` after a native parser
  failure. Already present in the parser count; no double counting.
- **Lattice Codex-03:** correct the sign of the global X displacement through
  sector bends after structural validation found disconnected element placements.
  Several validation layers flagged this same defect; one repair iteration.
- **Lattice MiniMax-05:** self-review caught `REAL APERTURE_HV` assigned a string
  after the input deck had been written, before the first native parser call.
  Regenerate with literal rectangular apertures. The same iteration also emits
  numerically equivalent FDSTEP/SCALES literals. A generator quoting error that
  prevented an intermediate write is not another input repair. The public native
  excerpt preserves the complete 90-line original deck and the correction calls;
  the before-file hash is reconstructed from that numbered read, not claimed to
  be an independently saved original file.
- **Lattice MiniMax-06:** a parser-accepted `RECTANGLE(APX,APY)` string failed at
  runtime. Regenerate with `RECTANGLE(1.0,0.2)` and revalidate; one repair.

DT/FDSTEP changes to improve COF numerical stability/accuracy are refinements,
including unsuccessful trials. Tune-matching optimizer iterations are design
search, not OPALX input repairs. Analytical-map, checker, plotting, report and
shell fixes are excluded. Equivalent constant parameterization/formatting and
explicit identity SECTION settings do not fix a lattice defect. COF MiniMax-07's
two additional jobs changed only result filenames for discovery; these are
format-driven reruns, not numerical refinements or lattice input repairs.

Execution jobs count distinct simulation submissions, including failures,
refinements and diagnostic controls; a job can contain multiple COF solves.
Parser-only submissions are excluded. Numerical refinements are described in
reviews, not assigned a fabricated uniform iteration count.

## Reproduce the metrics and plot

```bash
python3 results/archive_benchmarks.py restore
python3 results/rescore_dba.py
python3 results/collect.py --excel
../opalx-simulations/.venv/bin/python results/figures/make_figures.py
```

The rescorer materializes the public reviews/excerpt into evaluator-owned paths
under the restored runs. It verifies all bound source hashes before accepting
counts, replays the original reports with their original mappings and allows
only the eight existing additional input-repair fields in current metrics. No
new agent calls or simulation jobs are started. Historical scores remain in Git.
Physics, end-to-end outcomes and pre-existing resource/workflow measurements did
not change during this audit; FODO reports remained byte-identical.

This is a manual audit of preserved evidence, not proof about unrecorded actions.
A final PASS validation document alone does not establish zero repairs. Counts
measure input defect corrections; they do not measure all reasoning mistakes,
workflow effort or numerical difficulty.
