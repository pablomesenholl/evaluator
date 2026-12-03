# fodo-vague-minimax-05

- **Verdict:** physics unscorable overall; automated end-to-end **failed** because
  nominal tracking ends at 2.005111 m (5.111 mm error, limit 2 mm). The first row is
  at 18.4 mm, so envelope/emittance coverage also fails; analytic CSV lacks entrance
  coverage. Four matching checks pass. No extrapolation or acceptance-band changes.
- **Mapping:** selected designated nominal `001-main`, preserving convergence analysis
  separately; draft kept, reviewed mapping completes numerical files, matching values
  transcribed from generation.md with source hash, report and all parser/job records.
  Prompt/input identity and all 109 nominal HDF5 dumps verified. Original files unchanged.
- **Parser:** 3 calls, 1 failure, 1 repair; both tracking jobs timed, total 6.47583 s.
- **Telemetry:** incomplete usage flagged; recorded input/output/cache-read
  355,055 / 275,042 / 40,634,632; native/launcher times 3,219.292 / 3,065.576 s.
- **Qualitative:** timestep-halving study is included in report and runtime accounting;
  its result was not substituted for the nominal result to improve the score.

Score: `../../fodo-vague-minimax-05.score.json`.
