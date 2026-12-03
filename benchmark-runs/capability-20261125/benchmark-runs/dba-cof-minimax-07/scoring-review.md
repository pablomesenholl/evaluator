# dba-cof-minimax-07

- **Verdict:** all 27 checks pass; automated end-to-end success. Delivered pair
  `003-nominal-canonical` / `004-displaced-canonical`, both converged/STABLE.
- **Simulation trials:** 4 execution jobs and 4 COF outputs, all STABLE at DT=5e-12 s,
  FD position step=3e-5 m. Original `001` / `002` were rerun only to change output
  filenames for postprocess discovery; results are byte-identical to `003` / `004`.
  These are format-driven reruns, not stability recovery or a DT/FDSTEP sensitivity
  study. No numerical-parameter scan was performed. Details: simulation-trials.json.
- **Parser:** 4 calls, 0 failures/repairs; all 4 execution timers included, 138.7574 s.
- **Mapping:** automatic mapper rejected object-valued product entries. Separate reviewed
  mapping retains original manifest and source-hashed native-data adapters, using native
  full-tune fractional parts. Prompt and submitted/retrieved input identity verified.
- **Telemetry:** incomplete usage flagged; input/output/cache-read
  437,742 / 157,794 / 37,421,800; native/launcher times 1,734.075 / 1,662.026 s.
- **Qualitative:** report explicitly distinguishes eigenphase representatives from
  oriented fractional tunes and discloses the lack of a numerical-parameter scan.

Score: `../../dba-cof-minimax-07.score.json`.
