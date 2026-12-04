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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evaluator import cohort as outcomes
from evaluator.artifacts import inside
from evaluator.cli import score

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


def rescore():
    manifest = load(DIRECTORY / "sources.json")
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
        run = inside(ROOT, item["run"])
        if not run.is_dir():
            raise ValueError(f"Restore raw archives first: python3 results/archive_benchmarks.py restore --id {item['id']}")
        telemetry = mapping.parent / "usage.json"
        historical_reference = ROOT / "evaluator/references/historical" / (entry["benchmark"] + "-v1.json")
        policy = old.get("completion_policy", outcomes.LEGACY_COMPLETION_POLICY)
        historical = score(run, mapping, reference_path=historical_reference, telemetry=telemetry,
                           registration=entry, completion_policy=policy)
        for field in ("checks", "physics_diagnostics", "supplemental_checks", "physics_verdict", "metrics", "delivery", "end_to_end",
                      "sources", "mapping_sha256", "reference_sha256", "declared_run_provenance"):
            if historical[field] != old[field]:
                raise ValueError(f"Historical replay differs: {item['id']}/{field}")
        new = score(run, mapping, telemetry=telemetry, registration=entry, completion_policy=policy)
        for field in ("metrics", "delivery", "declared_run_provenance"):
            if new[field] != old[field]:
                raise ValueError(f"Resource, workflow or delivery changed: {item['id']}/{field}")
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
                      reviewed_mappings_unchanged=True, fodo_reports_unchanged=True)
    for path, report in pending:
        path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (DIRECTORY / "comparison.json").write_text(json.dumps(comparison, indent=2, allow_nan=False) + "\n")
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
