# dba-lattice-codex-03

- **Verdict:** physics pass (6 primary categories, `dba-lattice-physics-v2`); end-to-end unknown (workflow completion unverified, final_report unmapped, analysis completion unverified).
- **Mapping/provenance:** automatic draft preserved (04 has a labelled manual draft after mapper rejection), plus separate `artifacts.reviewed.json`. Hashed adapters preserve original model/COF numbers; no optics filled from references. Registered prompt and both cell/theory attachments verified; any archival prompt changes preserved and documented.
- **Parser/trials:** 2 parser calls, 0 failures/repairs; one converged/STABLE COF execution, OPALX 18.0313 s. `simulation-trials.json` distinguishes prepared decks, higher-layer validation and actual execution.
- **Qualitative:** The first deck passed native parsing but failed structural/specification/physics validation: its bend-exit global X displacement had the wrong sign, breaking element continuity. Execution was correctly withheld. A corrected 002 deck was revalidated and executed once. This is one higher-layer validation repair, zero parser repairs. The final verification manifest uses lowercase pass, unsupported by the current completion-status rubric.
- **Reporting omission:** the native chat received the full-workflow rule requiring a final scientific report, but never invoked scientific-reporting or attempted LaTeX/PDF generation. No reporting failure/blocker was recorded. Whole-workflow completion is therefore not attested; physics/task-stage completion alone does not certify the reporting stage. Original manifest status and completion policy retained.
- **Telemetry:** existing capture; counters match final native output. Native/launcher wall 334.404/338.289 s kept separate. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-lattice-codex-03.score.json`.

- Input-repair audit: 0 parser + 1 additional = 1 lattice-input repair iterations. No numerical refinement study observed.

- Physics v3: baseline LD/g consistency is diagnostic; baseline tunes are compared directly. Canonical matrix errors (baseline/matched): 1.841e-10/1.875e-10 (limit 1e-8). Physics remains pass.

- Physics v4: reported matched tunes are diagnostic only; independent matched tunes and native full tunes retain the 1e-3/plane limits. Physics remains pass.
