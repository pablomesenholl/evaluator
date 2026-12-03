# dba-lattice-codex-02

- **Verdict:** physics pass, 34/34 checks; end-to-end unknown (workflow completion unverified, final_report unmapped, analysis completion unverified). Largest COF full-tune target error 5.72e-10, allowed 0.001.
- **Mapping/provenance:** automatic draft preserved (04 has a labelled manual draft after mapper rejection), plus separate `artifacts.reviewed.json`. Hashed adapters preserve original model/COF numbers; no optics filled from references. Registered prompt and both cell/theory attachments verified; any archival prompt changes preserved and documented.
- **Parser/trials:** 1 parser calls, 0 failures/repairs; one converged/STABLE COF execution, OPALX 29.7541 s. `simulation-trials.json` distinguishes prepared decks, higher-layer validation and actual execution.
- **Qualitative:** One successful COF at DT=20 ps; no refinement scan. The agent paraphrased its archived request. The native user message matches the registered original, so this is an archival/provenance defect, not evidence that a different task was supplied. Both original and paraphrase are retained. The selected manifest has no completion status.
- **Reporting omission:** the native chat received the full-workflow rule requiring a final scientific report, but never invoked scientific-reporting or attempted LaTeX/PDF generation. No reporting failure/blocker was recorded. Whole-workflow completion is therefore not attested; physics/task-stage completion alone does not certify the reporting stage. Original manifest status and scoring rules unchanged.
- **Telemetry:** existing capture; counters match final native output. Native/launcher wall 217.055/221.651 s kept separate. Input includes cached input; missing counters remain null. Evidence: `scoring-audit.json`, `raw-verification.json`.

Score: `../../dba-lattice-codex-02.score.json`.
