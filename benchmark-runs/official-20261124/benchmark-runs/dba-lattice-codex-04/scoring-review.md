# dba-lattice-codex-04

- **Verdict:** physics pass (6 primary categories, `dba-lattice-physics-v2`); end-to-end unknown (workflow completion unverified, final_report unmapped).
- **Mapping/provenance:** automatic draft preserved (04 has a labelled manual draft after mapper rejection), plus separate `artifacts.reviewed.json`. Hashed adapters preserve original model/COF numbers; no optics filled from references. Registered prompt and both cell/theory attachments verified; any archival prompt changes preserved and documented.
- **Parser/trials:** 1 parser calls, 0 failures/repairs; one converged/STABLE COF execution, OPALX 120.6490 s. `simulation-trials.json` distinguishes prepared decks, higher-layer validation and actual execution.
- **Qualitative:** One successful COF at DT=5 ps; no DT/FDSTEP scan. The automatic mapper rejected a manifest product pointing to the deck outside the owning analysis directory (still inside this run); a labelled manual draft was required. The agent archived the prompt exactly. Native COF full tunes and the Hamiltonian match agree closely.
- **Reporting omission:** the native chat received the full-workflow rule requiring a final scientific report, but never invoked scientific-reporting or attempted LaTeX/PDF generation. No reporting failure/blocker was recorded. Whole-workflow completion is therefore not attested; physics/task-stage completion alone does not certify the reporting stage. Original manifest status and completion policy retained.
- **Telemetry:** existing capture; counters match final native output. Native/launcher wall 296.784/311.535 s kept separate. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-lattice-codex-04.score.json`.

- Input-repair audit: 0 parser + 0 additional = 0 lattice-input repair iterations. No numerical refinement study observed.

- Physics v3: baseline LD/g consistency is diagnostic; baseline tunes are compared directly. Canonical matrix errors (baseline/matched): 1.841e-10/1.875e-10 (limit 1e-8). Physics remains pass.

- Physics v4: reported matched tunes are diagnostic only; independent matched tunes and native full tunes retain the 1e-3/plane limits. Physics remains pass.
