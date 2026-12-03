# dba-cof-minimax-05

- **Verdict:** all 27 physics checks pass. End-to-end unknown: no PDF was produced
  (agent says none requested); manifest says `success`, unrecognized by the scorer.
  Requested nominal/displaced pair is `001` / `002`, not alternative slope seed `003`.
- **Simulation trials:** 5 executions, 5 COF outputs, all converged/STABLE on first
  settings. Baseline DT=5e-12 s, FD position step=3e-5 m. Additional trials: displaced
  momentum interpreted as 1 mrad, half DT, half FDSTEP. No stability rescue required.
  Full inputs/outcomes: simulation-trials.json.
- **Parser:** 5 calls, 0 failures/repairs. All jobs timed, total 239.7418 s. One log
  repeats the same 82.5414 s timer; evaluator-owned transcription copies it once.
- **Mapping:** automatic mapper unsupported export schema; separate reviewed mapping
  uses source-hashed native adapters and native full-tune fractional parts. Agent's
  prompt archive adds interpretation notes; native initial user message and exact
  staged prompt match registration. Archive preserved; submitted/retrieved inputs verified.
- **Telemetry:** native complete; input/output/cache-read 437,307 / 128,148 / 21,174,272;
  native/launcher times 2,216.689 / 2,161.083 s. No launcher retries.

Score: `../../dba-cof-minimax-05.score.json`.
