# dba-cof-minimax-03

- **Verdict:** all 27 checks pass; automated end-to-end success. Selected requested
  pair: `001-nominal` / `002-displaced`, both converged and STABLE.
- **Simulation trials:** 6 benchmark executions, 6 saved COF results: 5 STABLE, 1 NON_UNIT_CIRCLE.
  Baseline DT=5e-12 s, FD position step=3e-5 m; quarter-DT checks for both seeds
  stayed stable. FD=1e-5 m converged but lost unit-circle classification; FD=1e-4 m
  remained stable. These are solver/stability trials, not parser repairs.
- **Parser:** 7 calls, 1 unsuccessful, 1 repair (reserved RING name collision).
  Chat audit found an additional successful drift-only smoke execution absent from the
  study index: 7 execution jobs total, 6 timed (242.7301 s subtotal), full sum unknown.
  Preliminary score/mapping retained as provisional files; final score includes the smoke
  job. Detailed inputs/results: simulation-trials.json.
- **Mapping:** automatic mapper rejected noncanonical export names; manual draft origin
  recorded, separate reviewed mapping uses source-hashed native-data schema adapters.
  Scored fractional tunes are fractional parts of the existing plane-labelled full tunes;
  principal eigenphases remain unchanged in original results. No optics recomputed.
  Prompt archive changed whitespace only; mapped exact staged original. Inputs verified.
- **Telemetry:** native usage complete; input/output/cache-read
  354,116 / 160,854 / 31,120,836; native/launcher 1,627.566 / 1,643.096 s.
- **Qualitative:** report correctly separates fixed-point convergence from stability.

Score: `../../dba-cof-minimax-03.score.json`.
