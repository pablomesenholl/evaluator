# Reviewed FODO evidence

These files support the current 20 FODO scores and reviewed mappings stored in
the benchmark cohorts. Original agent files remain in the published raw archives.

- `exports/`: nine full-cell analytical envelope CSVs and provenance sidecars.
- `source-mappings/` and `reviewed-sources.json`: pinned original analytical CSV
  selections and source hashes needed to reproduce those exports. These are
  extraction inputs; each run's `artifacts.reviewed.json` is its scoring mapping.
- `input-repairs/`: completed, source-hashed reviews for all 20 FODO runs, including
  explicit zeros. Only lattice-input repairs count.
- `completion-review.json`: the user's confirmation of MiniMax vague-03 completion;
  its original manifest status `success` is accepted by the current alias policy.

Two analytical exports come from archived full-cell JSON profiles; seven evaluate
reviewed agent transfer functions using their saved nominal parameters. They use
no independent-reference values, rematching or fitting. Extraction verifies every
original CSV row and rejects disagreement above 0.00001%. Codex vague-05 already
has a complete analytical CSV and needs no export.

Input repairs beyond the native parser: MiniMax precise-04 corrected its lattice
correlation entry once; MiniMax vague-04 corrected quoted source references twice
(one input lineage, two iterations). These are three layer-2 repairs, two detected
at runtime. Layers 3/4 have reviewed zeros. Analysis, report, checker and shell
repairs, diagnostics additions and numerical refinements are excluded. Seven
parser repairs plus these three give ten repairs across seven FODO runs.

After restoring raw evidence, `python3 results/rescore_fodo.py` stages these files
and recomputes the registered scores. Add `--extract-analytical` with NumPy to
verify and reproduce the analytical exports from their original source mappings.
The extractor is dataset-specific, evaluates explicitly reviewed hash-pinned
mathematics, and is not a general Python sandbox.
