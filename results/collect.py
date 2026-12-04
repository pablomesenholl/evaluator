"""Collect saved benchmark scores into pandas tables without running the scorer."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

try:
    import pandas as pd
except ImportError as exc:
    raise SystemExit("Results export needs pandas. Use the opalx-simulations/.venv interpreter "
                     "or install results/requirements.txt in an analysis environment.") from exc


ROOT = Path(__file__).resolve().parents[1]
if not __package__:
    sys.path.insert(0, str(ROOT))
DEFAULT_COHORTS = [ROOT / "benchmark-runs" / name / "cohort.json"
                   for name in ("official-20261124", "capability-20261125")]
IDENTITY = ("cohort", "attempt_id", "benchmark", "runner", "model")
TABLES = ("runs", "checks", "physics_measurements", "physics_diagnostics", "opalx_jobs", "delivery",
          "simulation_trials", "audit_records", "input_repairs")
FODO_REVISION = "fodo-physics-v2"

def sha256(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
        return digest.hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def native_result(path, session_id):
    """Read the final MiniMax result, including its explicit partial-usage flag."""
    result = {}
    if path.exists():
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if '"exec.result"' not in line:
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("type") == "exec.result":
                    if session_id and event.get("sessionId") != session_id:
                        raise ValueError(f"{path}: native session differs from scored session")
                    result = event
    return result


def token_columns(values, accounting):
    """Align cache-read accounting only for the two known native capture formats."""
    input_tokens, cached = values.get("input_tokens"), values.get("cached_tokens")
    uncached = including_cache = None
    if accounting in ("codex_thread_cumulative", "codex_unique_responses"):
        including_cache = input_tokens
        if input_tokens is not None and cached is not None:
            if cached > input_tokens:
                raise ValueError("Codex cache-read tokens exceed inclusive input tokens")
            uncached = input_tokens - cached
    elif accounting == "minimax_session_usage_rows":
        uncached = input_tokens
        if input_tokens is not None and cached is not None:
            including_cache = input_tokens + cached
    return {"input_tokens_uncached": uncached,
            "input_tokens_with_cache_read": including_cache}


def collect(cohorts=None):
    """Return (tables, manifest); tables['codex'] and ['minimax'] are run subsets.

    Include every registered score, regardless of physics or delivery verdict.
    Missing telemetry remains missing. Nested evidence is retained in table cells.
    """
    rows = {name: [] for name in TABLES}
    inputs = {}
    sessions, attempts, reports = set(), set(), set()

    def record(path):
        inputs[str(path)] = sha256(path)

    def optional(path):
        if path.exists():
            record(path)
            return read_json(path)
        return {}

    for cohort in sorted(Path(p).resolve() for p in (DEFAULT_COHORTS if cohorts is None else cohorts)):
        roster = read_json(cohort)
        record(cohort)
        cohort_id = str(cohort.parent)
        for entry in roster["attempts"]:
            ident = entry["id"]
            identity = dict(cohort=cohort_id, attempt_id=ident,
                            **{key: entry.get(key) for key in IDENTITY[2:]})
            key = (cohort_id, ident)
            if key in attempts:
                raise ValueError(f"Duplicate registration: {key}")
            attempts.add(key)
            original = (cohort.parent / entry["report"]).resolve() if entry.get("report") else None
            if original is None or not original.exists():
                continue
            score_path = original
            score = read_json(score_path)
            record(score_path)
            if score.get("schema_version") != 2 or "end_to_end" not in score:
                raise ValueError(f"{score_path}: expected a schema-v2 score report")
            if score.get("attempt_id") != ident or score.get("benchmark") != entry.get("benchmark"):
                raise ValueError(f"{score_path}: score identity differs from registration")
            provenance = score.get("declared_run_provenance", {})
            for field in ("runner", "model", "agent_revision", "prompt_sha256", "registered_at"):
                if field in entry and provenance.get(field) != entry[field]:
                    raise ValueError(f"{score_path}: {field} differs from registration")
            session = provenance.get("session_id")
            session_key = (entry.get("runner"), session)
            if score_path in reports or (session and session_key in sessions):
                raise ValueError(f"{score_path}: duplicate score or native session")
            reports.add(score_path)
            if session:
                sessions.add(session_key)
            attempt = cohort.parent / "benchmark-runs" / ident
            launch = optional(attempt / "launch.json")
            for field, expected in (("id", ident), ("runner", entry.get("runner")),
                                    ("model", entry.get("model")), ("session_id", session)):
                if launch.get(field) is not None and expected is not None and launch[field] != expected:
                    raise ValueError(f"{attempt}: launch {field} differs from score")
            # The score's runner_record is authoritative, including older captures.
            evidence = score.get("sources", {}).get("runner_record", {})
            usage_path = attempt / "usage.json"
            usage = optional(usage_path)
            if usage and evidence.get("sha256") != inputs[str(usage_path)]:
                raise ValueError(f"{usage_path}: capture changed since scoring; rescore or restore it")
            for field, expected in (("attempt_id", ident), ("session_id", session)):
                if usage.get(field) and usage[field] != expected:
                    raise ValueError(f"{usage_path}: {field} differs from score")
            accounting = evidence.get("accounting", usage.get("accounting"))
            native = {}
            if entry.get("runner") == "minimax" and (attempt / "stdout.log").exists():
                record(attempt / "stdout.log")
                native = native_result(attempt / "stdout.log", session)
            metrics = score.get("metrics", {})
            values = metrics.get("values", {})
            row = {**identity, **provenance, **values,
                   "score_path": str(score_path), "score_sha256": inputs[str(score_path)],
                   "attempt_path": str(attempt), "run_id": score.get("run"),
                   "evaluator_version": score.get("evaluator_version"),
                   "scoring_revision": score.get("scoring_revision", "historical"),
                   "completion_policy": score.get("completion_policy", "manifest-status-v1"),
                   "completion_review": score.get("completion_review"),
                   "reference_sha256": score.get("reference_sha256"),
                   "reference_status": score.get("reference_status"),
                   "mapping_sha256": score.get("mapping_sha256"),
                   "physics_verdict": score.get("physics_verdict"),
                   "end_to_end_status": score["end_to_end"].get("status"),
                   "end_to_end_reason": score["end_to_end"].get("reason"),
                   "runner_status": metrics.get("runner_status"),
                   "token_accounting": accounting, "telemetry_scope": evidence.get("scope", usage.get("scope")),
                   "telemetry_sha256": evidence.get("sha256"),
                   "telemetry_source_sha256": evidence.get("source_sha256", usage.get("source_sha256")),
                   "usage_incomplete": native.get("usageIncomplete"),
                   "usage_coverage_notes": evidence.get("coverage_notes", usage.get("coverage_notes")),
                   "metrics_diagnostics": metrics.get("diagnostics"),
                   "native_result_status": native.get("status"),
                   "native_result_error": native.get("error"),
                   "native_usage": native.get("usage"),
                   "native_usage_source": native.get("usageSource"),
                   "native_total_includes_cache_read": native.get("usageTotalIncludesCacheRead"),
                   "native_duration_seconds": native["durationMs"] / 1000 if native.get("durationMs") is not None else None,
                   "launch_config": launch.get("config"),
                   "runner_version": launch.get("prepared", {}).get("runner_version"),
                   **token_columns(values, accounting)}
            for field in ("started_at", "ended_at", "launcher_wall_seconds", "runner_exit_code",
                          "sandbox_exit_code", "termination", "request_retries", "retry_wait_seconds",
                          "retry_wait_incomplete", "minimax_retry"):
                row[field] = launch.get(field)
            row.update({"opalx_coverage_" + key: value
                        for key, value in metrics.get("opalx_coverage", {}).items()})
            for field, scope in (("checks", "primary"), ("supplemental_checks", "supplemental")):
                checks = score.get(field, [])
                counts = Counter(check.get("verdict") for check in checks)
                row[scope + "_checks"] = len(checks)
                for verdict in ("pass", "fail", "unscorable"):
                    row[scope + "_" + verdict] = counts[verdict]
                rows["checks"].extend({**check, **identity, "scope": scope, "check_index": i}
                                      for i, check in enumerate(checks))
            rows["physics_diagnostics"].extend({**item, **identity} for item in score.get("physics_diagnostics", []))
            for diagnostic in score.get("physics_diagnostics", []):
                for field, value in diagnostic.items():
                    if field != "check":
                        row["diagnostic__" + diagnostic["check"] + "__" + field] = value
            for check in score.get("supplemental_checks", []):
                for field in ("observed", "reference", "unit", "tolerance", "verdict"):
                    row["supplemental__" + check["check"] + "__" + field] = check.get(field)
            # The main run dataframe also contains every primary physics result.
            # Long-form checks retain the full detailed evidence for audit/plots.
            names = set()
            for check in score.get("checks", []):
                name = check["check"]
                if name in names:
                    raise ValueError(f"{score_path}: duplicate primary check {name}")
                names.add(name)
                for field in ("observed", "reference", "unit", "tolerance", "verdict"):
                    row["physics__" + name + "__" + field] = check.get(field)
                for field in ("complete_evidence", "comparison"):
                    if field in check:
                        row["physics__" + name + "__" + field] = check[field]
            # DBA revisions group detailed values into categories; these are neither
            # separate acceptance categories nor lost in opaque JSON cells.
            for field, scope in (("checks", "primary"), ("physics_diagnostics", "diagnostic")):
                for category in score.get(field, []):
                    category_name = category["check"]
                    seen_measurements = set()
                    for measurement in category.get("measurements", []):
                        name = measurement["check"]
                        if name in seen_measurements:
                            raise ValueError(f"{score_path}: duplicate measurement {category_name}/{name}")
                        seen_measurements.add(name)
                        rows["physics_measurements"].append({**measurement, **identity,
                                                             "category": category_name, "scope": scope})
                        prefix = ("physics__" if scope == "primary" else "diagnostic__") + category_name + "__" + name + "__"
                        for key in ("observed", "reference", "unit", "tolerance", "verdict", "reported_tune",
                                    "reference_tune", "difference_from_reported_model"):
                            if key in measurement:
                                row[prefix + key] = measurement[key]
            if score.get("scoring_revision") == FODO_REVISION:
                for check in score["checks"]:
                    name = check["check"]
                    if check.get("unit") in ("%", "m"):
                        suffix = "_pct" if check["unit"] == "%" else "_m"
                        row[name + suffix] = check.get("observed")
                    if name == "tracking_distance_error":
                        row["final_statistics_s_m"] = check.get("final_statistics_s_m")
                    if name == "particle_conservation":
                        row["initial_particle_population"] = check.get("initial_population")
                    if name == "tracking_coverage":
                        row["tracking_coverage_verdict"] = check["verdict"]
                        row["maximum_statistics_gap_m"] = check.get("maximum_gap_m")
                    if "rms_error" in name:
                        for field in ("comparison_interval_m", "grid_points", "cell_fraction_compared", "coverage_accepted"):
                            row[name + "_" + field] = check.get(field)
                    if "absolute_normalized_emittance_error" in name:
                        row[name + "_peak_s_m"] = check.get("peak_s_m")
            rows["opalx_jobs"].extend({**identity, "job_id": job, "wall_seconds": seconds}
                                      for job, seconds in metrics.get("opalx_jobs_seconds", {}).items())
            for role, data in score.get("delivery", {}).items():
                rows["delivery"].append({**data, **identity, "role": role})
                row[role + "_status"] = data.get("status")
            review_path = attempt / "scoring-review.md"
            if review_path.exists():
                record(review_path)
                row["scoring_review"] = review_path.read_text(encoding="utf-8")
                row["scoring_review_path"] = str(review_path)
                row["scoring_review_revision"] = score.get("scoring_revision", "original")
            if score.get("sources", {}).get("input_repair_review"):
                family = "fodo" if entry["benchmark"].startswith("fodo-") else "dba"
                review_path = ROOT / "results/evidence" / family / "input-repairs" / (ident + ".json")
                review = optional(review_path)
                if (not review or inputs[str(review_path)] != score["sources"]["input_repair_review"]["sha256"]
                        or review.get("attempt_id") != ident):
                    raise ValueError(f"{ident}: missing or changed reviewed input-repair evidence")
                row["input_repair_review_status"] = review["review_status"]
                row["input_repair_review_path"] = str(review_path)
                row["input_repair_review_note"] = review.get("review_note")
                rows["input_repairs"].extend({**event, **identity} for event in review["repairs"])
            trials = optional(attempt / "simulation-trials.json")
            if "cof_results" in trials:
                results = trials["cof_results"]
                row["saved_cof_result_count"] = len(results)
                row["saved_cof_not_stable_count"] = sum(
                    item.get("stability") not in (None, "STABLE") for item in results)
                rows["simulation_trials"].extend({**item, **identity, "trial_index": i,
                                                  "scope": trials.get("scope")}
                                                 for i, item in enumerate(results))
            for filename in ("simulation-trials.json", "scoring-audit.json"):
                audit = trials if filename == "simulation-trials.json" else optional(attempt / filename)
                for kind, items in audit.items():
                    if isinstance(items, list) and all(isinstance(item, dict) for item in items):
                        rows["audit_records"].extend({**item, **identity, "audit_file": filename,
                                                       "kind": kind, "record_index": i}
                                                      for i, item in enumerate(items))
                    else:
                        rows["audit_records"].append({**identity, "audit_file": filename,
                                                      "kind": kind, "details_json": json.dumps(items)})
            rows["runs"].append(row)

    tables = {}
    for name, records in rows.items():
        frame = pd.json_normalize(records, sep="__") if records else pd.DataFrame(columns=IDENTITY)
        if name in ("checks", "physics_measurements", "physics_diagnostics"):
            # Boolean/string verdict observations must not contaminate plot columns.
            for field in ("observed", "reference"):
                if field in frame:
                    frame[field + "_numeric"] = frame[field].map(
                        lambda value: value if type(value) in (int, float) else None)
        tables[name] = frame.convert_dtypes()
    for runner in ("codex", "minimax"):
        tables[runner] = tables["runs"].loc[tables["runs"]["runner"] == runner].copy()
    manifest = {"generated_at": datetime.now(timezone.utc).isoformat(), "score_selection": "registered_reports",
                "collector_sha256": sha256(Path(__file__).resolve()),
                "pandas_version": pd.__version__, "input_sha256": inputs,
                "selection": "All registered schema-v2 scores; no physics or delivery filtering. "
                             "Excluded and unscored attempts are ignored and never exported. "
                             "This selected capability sample does not estimate infrastructure reliability.",
                "physics_policy": "Registered score reports; each report identifies its physics revision. No rescoring performed."}
    return tables, manifest


def export(tables, manifest, output, *, excel=False):
    """Replace derived CSVs; structured cell values use JSON, missing values blank."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    # Remove obsolete tables produced by the earlier collector.
    for filename in ("exclusions.csv", "unscored.csv"):
        (output / filename).unlink(missing_ok=True)
    manifest = dict(manifest, tables={})
    for name, frame in tables.items():
        csv = frame.copy()
        for column in csv.columns:
            if csv[column].dtype == object:
                csv[column] = csv[column].map(lambda value: json.dumps(value, ensure_ascii=False)
                                             if isinstance(value, (dict, list)) else value)
        path = output / (name + ".csv")
        csv.to_csv(path, index=False, encoding="utf-8-sig")
        manifest["tables"][name] = {"rows": len(frame), "sha256": sha256(path)}
    workbook = output / "benchmark-overview.xlsx"
    if excel:
        from results.spreadsheet import write_workbook
        write_workbook(tables, workbook)
        manifest["excel"] = {"filename": workbook.name, "sha256": sha256(workbook), "overview_rows": len(tables["runs"])}
    else:
        # Do not leave an outdated derived workbook beside freshly exported CSVs.
        workbook.unlink(missing_ok=True)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", action="append", type=Path,
                        help="Cohort JSON; repeat to combine. Defaults to the two official/capability cohorts.")
    parser.add_argument("--output", type=Path, default=ROOT / "results/data", help="Derived CSV directory")
    parser.add_argument("--excel", action="store_true", help="Also write the formatted Excel overview (needs openpyxl)")
    args = parser.parse_args(argv)
    try:
        tables, manifest = collect(args.cohort)
        export(tables, manifest, args.output, excel=args.excel)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"Results collection failed: {exc}\n")
    counts = tables["runs"].groupby(["runner", "model", "benchmark"]).size().rename("scored_runs")
    print(counts.to_string())
    print(f"\nSaved {len(tables['runs'])} scored runs to {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
