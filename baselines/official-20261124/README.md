# Published launch baseline

| Component | Recorded version |
| --- | --- |
| accelerator-agent | `69a814d5bd5aa602649368fabccc397fa15a2615` |
| Codex CLI / model | 0.171.0 / `gpt-6.2-sol` |
| MCode / model | 0.7.9 / `minimax/MiniMax-M3.1-Flash` |
| Agent job revision | `c26b61283c4078c2647dd1e764426dba5e3b6ed8` |
| OPALX revision | `147a7ef7afb916fff41d30447fca4d7af00f4861` |

`baseline.json` records the backend image/executable, runner runtime identities,
models and calibration provenance. Per-attempt `launch.json` records identify
the configuration actually used. The runner JSON files retain the configurations
used during collection; the 20-minute MiniMax first-response variant is explicit.
Reasoning settings were runner defaults. Codex's inner sandbox was bypassed inside
mandatory evaluator Bubblewrap; MCode used full tool permission.

`calibration/` contains independent optics, archived calibration reports and selected
native DBA outputs. FODO's current 5% absolute normalized-emittance calibration is
in [../fodo-physics-v2/](../fodo-physics-v2/README.md); the original FODO calibration
report here documents the independent campaign, including its earlier criteria.
DBA lattice validates baseline/matched native cases, not a full convergence sweep.

Recomputing scores needs no authenticated runner or Magnus installation. Use the
[main workflow](../../README.md) and [scoring definitions](../../docs/scoring.md).
