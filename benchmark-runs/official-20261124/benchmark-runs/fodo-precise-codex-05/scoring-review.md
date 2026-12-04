# fodo-precise-codex-05

- **Verdict:** physics pass (7 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic draft preserved; separate `artifacts.reviewed.json` completes CSV/figure paths, normalized-emittance aliases, snapshot units and provenance. Prompt verified byte-for-byte against registration and native user message. All 1,087 statistics rows and 11 HDF5 dumps verified against raw evidence; submitted/retrieved inputs identical.
- **Parser/execution:** 1 parser calls, 0 failures/repairs; 1 successful tracking executions; OPALX total 5.06900 s. Non-parser repairs below are not included in parser-repair counts.
- **Scope:** no independent rematching, analytic-optics derivation or analytic comparison found in executed commands or final report. Observable definitions and momentum normalization are within scope.
- **Qualitative:** A report-build shell command ended with status 143; the subsequent final build-v2 PDF completed and the runner exited normally. Shares the exact numeric seed-123456789 particle sample with 01/04 (different text formatting), hence identical scored physics histories. The first dump is downstream of injection, correctly identified in the report.
- **Telemetry:** existing native capture, counters match final runner output; native/launcher wall 355.146/371.583 s kept separate. Codex input includes cached input; cache-read is a subset. Missing counters remain null. Audit: `scoring-audit.json`; raw checks: `raw-verification.json`.

Score: `../../fodo-precise-codex-05.score.json`.

Lattice-input repairs: 0 parser + 0 other validation = 0; non-lattice repairs excluded.
