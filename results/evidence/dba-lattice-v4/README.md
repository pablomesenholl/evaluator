# DBA tune-matching physics revision 4

All ten retained runs use `dba-lattice-physics-v4`. **No physics verdict changes:**
Codex remains 5/5 pass and MiniMax remains 5/5 pass. Reporting and end-to-end
classifications remain separate and unchanged.

The analytical full-tune category now contains four primary measurements:

- Agent-reported baseline horizontal/vertical tunes versus the independent
  baseline reference.
- Independently recomputed matched horizontal/vertical tunes, using the agent's
  optimized LD/g, versus target full tunes (0.800, 1.700).

The tolerance remains 1e-3 per plane. The two agent-reported matched tune errors
move to `matched_reported_full_tune_error` in physics diagnostics, preserving
signed errors and their evidence. Incorrect or missing reported matched tunes
cannot fail physics or make the primary tune category unscorable. Missing
optimized parameters still prevent independently establishing matched tunes.

Native OPALX full tunes remain a primary comparison against the targets, with the
same 1e-3 tolerance. Matrix accuracy, parameter bounds/stability, geometry,
symplecticity, COF validity, dispersion and baseline consistency are unchanged.
The matrix tolerance and its independent validation remain those of revision 3.

`sources.json` pins the ten revision-3 reports at commit `64c71ce`.
`comparison.json` and `verdict-comparison.csv` record every previous/current
physics verdict. Reports retain `previous_physics_score` pointing to v3 and a
`physics_history` linking the original v1/v2/v3 reports. Profiles and scorers for
those historical revisions remain available; the rescorer verifies their
scientific results before writing current reports. The earlier v2-to-v3
comparison remains unchanged.

Reproduce after restoring raw evidence:

```bash
python3 results/rescore_dba.py
../opalx-simulations/.venv/bin/python results/collect.py --excel
../opalx-simulations/.venv/bin/python results/figures/make_figures.py
```

Exports expose reported matched tunes under diagnostic columns and keep the
four primary analytical tune measurements separate. The plotted native tune
errors, timing/token quantities and workflow table retain their values.
Original agent artifacts, reviewed mappings and resource/workflow metrics are
unchanged. No agent calls or simulations are launched for rescoring.
