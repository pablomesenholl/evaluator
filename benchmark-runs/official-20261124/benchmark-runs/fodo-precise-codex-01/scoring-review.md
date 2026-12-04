# fodo-precise-codex-01

- **Verdict:** physics pass (7 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic draft preserved; separate `artifacts.reviewed.json` completes CSV/figure paths, normalized-emittance aliases, snapshot units and provenance. Prompt verified byte-for-byte against registration and native user message. All 1,087 statistics rows and 11 HDF5 dumps verified against raw evidence; submitted/retrieved inputs identical.
- **Parser/execution:** 1 parser calls, 0 failures/repairs; 1 successful tracking executions; OPALX total 8.67249 s. Non-parser repairs below are not included in parser-repair counts.
- **Scope:** no independent rematching, analytic-optics derivation or analytic comparison found in executed commands or final report. Observable definitions and momentum normalization are within scope.
- **Qualitative:** Repaired an off-by-one assertion about HDF5 dump steps in the analysis script; this was not a parser repair. The first particle dump is at 0.184 m, not the entrance; the scored statistics start within 2 mm. Shares the exact numeric seed-123456789 particle sample with runs 04/05.
- **Telemetry:** existing native capture, counters match final runner output; native/launcher wall 362.727/369.120 s kept separate. Codex input includes cached input; cache-read is a subset. Missing counters remain null. Audit: `scoring-audit.json`; raw checks: `raw-verification.json`.

Score: `../../fodo-precise-codex-01.score.json`.

Lattice-input repairs: 0 parser + 0 other validation = 0; non-lattice repairs excluded.
