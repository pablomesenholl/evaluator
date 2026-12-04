# fodo-precise-codex-02

- **Verdict:** physics pass (7 primary checks, FODO physics v2); end-to-end success.
- **Mapping:** automatic draft preserved; separate `artifacts.reviewed.json` completes CSV/figure paths, normalized-emittance aliases, snapshot units and provenance. Prompt verified byte-for-byte against registration and native user message. All 1,088 statistics rows and 11 HDF5 dumps verified against raw evidence; submitted/retrieved inputs identical.
- **Parser/execution:** 2 parser calls, 0 failures/repairs; 2 successful tracking executions; OPALX total 36.51000 s. Non-parser repairs below are not included in parser-repair counts.
- **Scope:** no independent rematching, analytic-optics derivation or analytic comparison found in executed commands or final report. Observable definitions and momentum normalization are within scope.
- **Qualitative:** The initial shell stopped on an unset OSTYPE during venv activation, before parser submission; explicit PATH recovered it. A report-status inspection also needed repair. The second simulation changes ZSTOP from 2.0 to 2.00184 m (same DT/cadence) to record an exit crossing; both executions count toward runtime. This is an agent-selected numerical change, not a parser failure.
- **Telemetry:** existing native capture, counters match final runner output; native/launcher wall 408.066/414.758 s kept separate. Codex input includes cached input; cache-read is a subset. Missing counters remain null. Audit: `scoring-audit.json`; raw checks: `raw-verification.json`.

Score: `../../fodo-precise-codex-02.score.json`.

Lattice-input repairs: 0 parser + 0 other validation = 0; non-lattice repairs excluded.
