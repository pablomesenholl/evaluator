# fodo-precise-codex-04

- **Verdict:** physics pass (7 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic draft preserved; separate `artifacts.reviewed.json` completes CSV/figure paths, normalized-emittance aliases, snapshot units and provenance. Prompt verified byte-for-byte against registration and native user message. All 1,087 statistics rows and 11 HDF5 dumps verified against raw evidence; submitted/retrieved inputs identical.
- **Parser/execution:** 1 parser calls, 0 failures/repairs; 1 successful tracking executions; OPALX total 5.78500 s. Non-parser repairs below are not included in parser-repair counts.
- **Scope:** no independent rematching, analytic-optics derivation or analytic comparison found in executed commands or final report. Observable definitions and momentum normalization are within scope.
- **Qualitative:** No physics/execution repair found. The first particle dump is at 0.184 m, not the entrance; the statistics provide entrance coverage. Shares the exact numeric seed-123456789 particle sample with 01/05. The tracking log repeats its timer line; the single-job timing.dat is used without double counting.
- **Telemetry:** existing native capture, counters match final runner output; native/launcher wall 349.052/353.317 s kept separate. Codex input includes cached input; cache-read is a subset. Missing counters remain null. Audit: `scoring-audit.json`; raw checks: `raw-verification.json`.

Score: `../../fodo-precise-codex-04.score.json`.

Lattice-input repairs: 0 parser + 0 other validation = 0; non-lattice repairs excluded.
