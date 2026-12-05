"""Recompute the 20 published DBA scores; compare with their committed originals.

Restore raw archives first. Requires the Git history identified in the evidence
manifest. No agent sessions, simulation jobs or telemetry recapture are started.
"""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluator import cohort as outcomes
from evaluator.artifacts import inside
from evaluator.cli import score
from evaluator.metrics import INPUT_REPAIR_FIELDS

DIRECTORY = ROOT / "results/evidence/dba"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def original_report(manifest, item):
    raw = subprocess.check_output(["git", "show", manifest["original_commit"] + ":" + item["score"]], cwd=ROOT)
    if hashlib.sha256(raw).hexdigest() != item["original_score_sha256"]:
        raise ValueError(f"Historical report differs: {item['id']}")
    return json.loads(raw)


def original_mapping(manifest, item):
    raw = subprocess.check_output(["git", "show", manifest["original_commit"] + ":" + item["mapping"]], cwd=ROOT)
    if hashlib.sha256(raw).hexdigest() != item["original_mapping_sha256"]:
        raise ValueError(f"Historical mapping differs: {item['id']}")
    return raw


def materialize_review(item, run, mapping):
    """Restore evaluator-owned review evidence; never rewrite agent artifacts."""
    directory = DIRECTORY / "input-repairs"
    review = load(directory / (item["id"] + ".json"))
    if review["attempt_id"] != item["id"] or review["run_id"] != run.name:
        raise ValueError(f"Input repair review belongs to another attempt: {item['id']}")
    prefix = "evaluator-review-dba-input-repairs-v1/"
    target = mapping["run_files"]["input_repair_review"]
    if target != prefix + "input-repair-review.json":
        raise ValueError("Unexpected input repair review destination")
    sources = [(directory / (item["id"] + ".json"), target)]
    excerpt = directory / "excerpts" / (item["id"] + ".json")
    if excerpt.exists():
        sources.append((excerpt, prefix + "native-evidence.json"))
    for source, relative in sources:
        destination = inside(run, relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(source.read_bytes())


def rescore():
    manifest = load(DIRECTORY / "sources.json")
    revision_directory = ROOT / "results/evidence/dba-lattice-v3"
    revision_sources = load(revision_directory / "sources.json")
    previous_lattice = {item["id"]: item for item in revision_sources["attempts"]}
    lattice_comparison = []
    latest_directory = ROOT / "results/evidence/dba-lattice-v4"
    latest_sources = load(latest_directory / "sources.json")
    previous_v3 = {item["id"]: item for item in latest_sources["attempts"]}
    latest_comparison = []
    rows, pending, preserved = [], [], {}
    # Record all FODO reports: this command must leave them byte-for-byte intact.
    for cohort in ROOT.glob("benchmark-runs/*/cohort.json"):
        for entry in load(cohort)["attempts"]:
            if entry["benchmark"].startswith("fodo-"):
                path = cohort.parent / entry["report"]
                preserved[path] = sha(path)
    ids = [item["id"] for item in manifest["attempts"]]
    if len(ids) != 20 or len(set(ids)) != 20:
        raise ValueError("Expected exactly 20 reviewed DBA attempts")
    for item in manifest["attempts"]:
        cohort = inside(ROOT, item["cohort"])
        entry = next(e for e in load(cohort)["attempts"] if e["id"] == item["id"])
        destination = inside(ROOT, item["score"])
        if destination != (cohort.parent / entry["report"]).resolve():
            raise ValueError("Registered report differs from the reviewed evidence manifest")
        mapping = inside(ROOT, item["mapping"])
        if sha(mapping) != item["mapping_sha256"]:
            raise ValueError(f"Reviewed mapping changed: {item['id']}")
        old = original_report(manifest, item)
        original_bytes = original_mapping(manifest, item)
        mapping_data = load(mapping)
        extended = json.loads(original_bytes)
        extended.setdefault("run_files", {})["input_repair_review"] = mapping_data["run_files"]["input_repair_review"]
        if extended != mapping_data:
            raise ValueError(f"Existing mapping roles changed: {item['id']}")
        run = inside(ROOT, item["run"])
        if not run.is_dir():
            raise ValueError(f"Restore raw archives first: python3 results/archive_benchmarks.py restore --id {item['id']}")
        telemetry = mapping.parent / "usage.json"
        historical_reference = ROOT / "evaluator/references/historical" / (entry["benchmark"] + "-v1.json")
        policy = old.get("completion_policy", outcomes.LEGACY_COMPLETION_POLICY)
        with tempfile.TemporaryDirectory(prefix="dba-historical-mapping-") as scratch:
            historical_mapping = Path(scratch) / "artifacts.reviewed.json"
            historical_mapping.write_bytes(original_bytes)
            historical = score(run, historical_mapping, reference_path=historical_reference, telemetry=telemetry,
                               registration=entry, completion_policy=policy)
        for field in ("checks", "physics_diagnostics", "supplemental_checks", "physics_verdict", "metrics", "delivery", "end_to_end",
                      "sources", "mapping_sha256", "reference_sha256", "declared_run_provenance"):
            if historical[field] != old[field]:
                raise ValueError(f"Historical replay differs: {item['id']}/{field}")
        materialize_review(item, run, mapping_data)
        new = score(run, mapping, telemetry=telemetry, registration=entry, completion_policy=policy)
        if entry["benchmark"] == "dba-lattice":
            previous = previous_lattice[item["id"]]
            raw = subprocess.check_output(["git", "show", revision_sources["previous_commit"] + ":" + item["score"]], cwd=ROOT)
            if hashlib.sha256(raw).hexdigest() != previous["previous_score_sha256"]:
                raise ValueError("Historical v2 lattice report changed")
            v2 = json.loads(raw)
            replay = score(run, mapping, reference_path=ROOT / "evaluator/references/historical/dba-lattice-v2.json",
                           telemetry=telemetry, registration=entry, completion_policy=policy)
            for field in ("checks", "physics_diagnostics", "metrics", "delivery", "end_to_end", "sources", "reference_sha256"):
                if replay[field] != v2[field]:
                    raise ValueError(f"Historical v2 replay differs: {item['id']}/{field}")
            new["previous_physics_score"] = dict(path=item["score"], git_commit=revision_sources["previous_commit"],
                                                 sha256=previous["previous_score_sha256"], scoring_revision=v2["scoring_revision"])
            v2_pointer = new["previous_physics_score"]
            previous = previous_v3[item["id"]]
            raw = subprocess.check_output(["git", "show", latest_sources["previous_commit"] + ":" + item["score"]], cwd=ROOT)
            if hashlib.sha256(raw).hexdigest() != previous["previous_score_sha256"]:
                raise ValueError("Historical v3 lattice report changed")
            v3 = json.loads(raw)
            replay_v3 = score(run, mapping, reference_path=ROOT / "evaluator/references/historical/dba-lattice-v3.json",
                              telemetry=telemetry, registration=entry, completion_policy=policy)
            for field in ("checks", "physics_diagnostics", "metrics", "delivery", "end_to_end", "sources", "reference_sha256"):
                if replay_v3[field] != v3[field]:
                    raise ValueError(f"Historical v3 replay differs: {item['id']}/{field}")
            new["previous_physics_score"] = dict(path=item["score"], git_commit=latest_sources["previous_commit"],
                                                 sha256=previous["previous_score_sha256"], scoring_revision=v3["scoring_revision"])
            new["physics_history"] = [dict(path=item["score"], git_commit=manifest["original_commit"],
                sha256=item["original_score_sha256"], scoring_revision="dba-lattice-physics-v1"),
                v2_pointer, new["previous_physics_score"]]
            latest_comparison.append(dict(attempt_id=item["id"], runner=entry["runner"],
                previous_physics=v3["physics_verdict"], revised_physics=new["physics_verdict"],
                metrics_unchanged=new["metrics"] == v3["metrics"],
                failed_checks=[c["check"] for c in new["checks"] if c["verdict"] == "fail"],
                unscorable_checks=[c["check"] for c in new["checks"] if c["verdict"] == "unscorable"]))
            # The saved v2-to-v3 comparison remains historical, independent of v4.
            matrix_check = next(c for c in replay_v3["checks"] if c["check"] == "analytical_one_turn_matrix_error")
            lattice_comparison.append(dict(attempt_id=item["id"], runner=entry["runner"],
                previous_physics=v2["physics_verdict"], revised_physics=replay_v3["physics_verdict"],
                matrix_errors={m["check"]:m["observed"] for m in matrix_check["measurements"]},
                failed_checks=[c["check"] for c in replay_v3["checks"] if c["verdict"] == "fail"],
                unscorable_checks=[c["check"] for c in replay_v3["checks"] if c["verdict"] == "unscorable"],
                metrics_unchanged=replay_v3["metrics"] == v2["metrics"]))
        for field in ("delivery", "declared_run_provenance"):
            if new[field] != old[field]:
                raise ValueError(f"Resource, workflow or delivery changed: {item['id']}/{field}")
        # Only the eight already-defined reviewed input repair counts may be added.
        previous_metrics = old["metrics"]
        current_metrics = {**new["metrics"], "values": {k: v for k, v in new["metrics"]["values"].items()
                                                       if k not in INPUT_REPAIR_FIELDS}}
        if current_metrics != previous_metrics:
            raise ValueError(f"Existing resource/workflow metrics changed: {item['id']}")
        if any(type(new["metrics"]["values"].get(k)) is not int for k in INPUT_REPAIR_FIELDS):
            raise ValueError(f"Incomplete or invalid input repair audit: {item['id']}")
        new["previous_score"] = dict(path=item["score"], git_commit=manifest["original_commit"], sha256=item["original_score_sha256"])
        pending.append((destination, new))
        checks = {c["check"]: c for c in new["checks"]}
        row = dict(attempt_id=item["id"], benchmark=entry["benchmark"], runner=entry["runner"],
                   original_physics=old["physics_verdict"], revised_physics=new["physics_verdict"],
                   original_end_to_end=old["end_to_end"]["status"], revised_end_to_end=new["end_to_end"]["status"],
                   end_to_end_reason=new["end_to_end"]["reason"], scoring_revision=new["scoring_revision"],
                   score_path=item["score"], original_failed_checks=[c["check"] for c in old["checks"] if c["verdict"] == "fail"])
        if entry["benchmark"] == "dba-cof":
            closure = {m["check"]: m for m in checks["closed_orbit_residual"]["measurements"]}
            row.update(nominal_closure=closure["nominal"]["observed"], displaced_closure=closure["displaced"]["observed"],
                       seed_agreement=checks["seed_agreement"]["observed"])
        rows.append(row)
    for path, expected in preserved.items():
        if sha(path) != expected:
            raise ValueError(f"FODO report changed unexpectedly: {path}")
    groups = []
    for benchmark, runner in sorted({(r["benchmark"], r["runner"]) for r in rows}):
        selected = [r for r in rows if (r["benchmark"], r["runner"]) == (benchmark, runner)]
        groups.append(dict(benchmark=benchmark, runner=runner, attempts=len(selected),
                           original=dict(Counter(r["original_physics"] for r in selected)),
                           revised=dict(Counter(r["revised_physics"] for r in selected))))
    comparison = dict(original_commit=manifest["original_commit"], runs=rows, groups=groups,
                      changed_verdicts=[r["attempt_id"] for r in rows if r["original_physics"] != r["revised_physics"]],
                      historical_replay_passed=True, resource_metrics_unchanged=True, delivery_unchanged=True,
                      original_mapping_roles_unchanged=True, reviewed_mappings_extended_with_input_reviews=True,
                      input_repair_review_revision=manifest["input_repair_review_revision"], fodo_reports_unchanged=True)
    for path, report in pending:
        path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (DIRECTORY / "comparison.json").write_text(json.dumps(comparison, indent=2, allow_nan=False) + "\n")
    (latest_directory / "comparison.json").write_text(json.dumps(dict(
        previous_revision="dba-lattice-physics-v3", scoring_revision="dba-lattice-physics-v4",
        historical_replay_passed=True, runs=latest_comparison,
        changed_verdicts=[r["attempt_id"] for r in latest_comparison if r["previous_physics"] != r["revised_physics"]]), indent=2) + "\n")
    with (latest_directory / "verdict-comparison.csv").open("w", newline="") as stream:
        fields = ["attempt_id", "runner", "previous_physics", "revised_physics", "metrics_unchanged"]
        writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(latest_comparison)
    (revision_directory / "comparison.json").write_text(json.dumps(dict(
        previous_revision="dba-lattice-physics-v2", scoring_revision="dba-lattice-physics-v3",
        historical_replay_passed=True, runs=lattice_comparison,
        changed_verdicts=[r["attempt_id"] for r in lattice_comparison if r["previous_physics"] != r["revised_physics"]]), indent=2) + "\n")
    with (revision_directory / "verdict-comparison.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["attempt_id", "runner", "previous_physics", "revised_physics", "baseline_matrix_error", "matched_matrix_error"])
        for row in lattice_comparison:
            writer.writerow([row[k] for k in ("attempt_id", "runner", "previous_physics", "revised_physics")]
                            + [row["matrix_errors"][role] for role in ("baseline", "matched")])
    fields = ["attempt_id", "benchmark", "runner", "original_physics", "revised_physics",
              "original_end_to_end", "revised_end_to_end", "end_to_end_reason",
              "nominal_closure", "displaced_closure", "seed_agreement"]
    with (DIRECTORY / "verdict-comparison.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return comparison


if __name__ == "__main__":
    try:
        result = rescore()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"DBA rescoring failed: {exc}")
    print(json.dumps(result["groups"], indent=2))
