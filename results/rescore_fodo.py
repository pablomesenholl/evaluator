"""Recompute the 20 published FODO scores using their reviewed evidence.

Restore the benchmark archives first. This does not launch agents or simulations.
The optional analytical extraction needs NumPy and uses only pinned, reviewed
agent calculations; ordinary rescoring uses the saved evidence exports.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluator.artifacts import inside
from evaluator.cli import score
from evaluator.cohort import COMPLETION_POLICY

EVIDENCE = ROOT / "results/evidence/fodo"
COHORTS = [ROOT / "benchmark-runs" / name / "cohort.json"
           for name in ("official-20261124", "capability-20261125")]


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rescore(*, extract_analytical=False):
    sources = load(EVIDENCE / "reviewed-sources.json")["attempts"]
    completion_path = EVIDENCE / "completion-review.json"
    completion = load(completion_path)
    pending = []
    with tempfile.TemporaryDirectory(prefix="fodo-evidence-") as scratch:
        scratch = Path(scratch)
        (scratch / "reviewed-sources.json").write_bytes((EVIDENCE / "reviewed-sources.json").read_bytes())
        for cohort in COHORTS:
            for entry in load(cohort)["attempts"]:
                if not entry["benchmark"].startswith("fodo-"):
                    continue
                ident = entry["id"]
                destination = cohort.parent / entry["report"]
                attempt = cohort.parent / "benchmark-runs" / ident
                run = (attempt / "output" / load(destination)["run"]).resolve()
                if not run.is_dir():
                    raise ValueError(f"Restore raw evidence first: python3 results/archive_benchmarks.py restore --id {ident}")
                mapping_path = attempt / "artifacts.reviewed.json"
                mapping = load(mapping_path)
                if ident in sources:
                    # Verify the original scientific sources even when reusing saved exports.
                    reviewed = sources[ident]
                    original_mapping = EVIDENCE / "source-mappings" / (ident + ".json")
                    if sha(original_mapping) != reviewed["original_mapping_sha256"]:
                        raise ValueError(f"Original analytical mapping changed: {ident}")
                    for name, expected in reviewed["source_sha256"].items():
                        if sha(inside(run, name)) != expected:
                            raise ValueError(f"Reviewed analytical source changed: {ident}/{name}")
                    export = EVIDENCE / "exports" / ident
                    if extract_analytical:
                        from results.fodo_evidence import export_curve
                        export_curve(run, original_mapping, ident, reviewed, scratch, materialize=False)
                        generated = scratch / "exports" / ident
                        # Code/provenance may change; the archived analytical values must not.
                        if (export / "analytic-envelope.csv").read_bytes() != (generated / "analytic-envelope.csv").read_bytes():
                            raise ValueError(f"Analytical export changed numerically: {ident}")
                        (export / "analytic-envelope.metadata.json").write_bytes(
                            (generated / "analytic-envelope.metadata.json").read_bytes())
                    for role, filename in (("analytic_curve", "analytic-envelope.csv"),
                                           ("analytic_curve_metadata", "analytic-envelope.metadata.json")):
                        target = inside(run, mapping["run_files"][role])
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes((export / filename).read_bytes())
                review = EVIDENCE / "input-repairs" / (ident + ".json")
                target = inside(run, mapping["run_files"]["input_repair_review"])
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(review.read_bytes())
                report = score(run, mapping_path, telemetry=attempt / "usage.json",
                               registration=entry, completion_policy=COMPLETION_POLICY)
                if ident == completion["attempt_id"]:
                    if report["sources"]["manifest"]["sha256"] != completion["original_manifest_sha256"]:
                        raise ValueError("Reviewed completion manifest changed")
                    report["completion_review"] = dict(path=str(completion_path.relative_to(ROOT)),
                                                       sha256=sha(completion_path), **completion)
                pending.append((destination, report))
        if len(pending) != 20:
            raise ValueError(f"Expected 20 published FODO runs, found {len(pending)}")
        for destination, report in pending:
            destination.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    return pending


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extract-analytical", action="store_true",
                        help="Also reproduce the nine saved analytical exports from reviewed agent sources (NumPy)")
    args = parser.parse_args()
    try:
        reports = rescore(extract_analytical=args.extract_analytical)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"FODO rescoring failed: {exc}\n")
    print(f"Saved {len(reports)} FODO reports at their registered cohort paths.")


if __name__ == "__main__":
    main()
