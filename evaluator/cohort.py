"""All-attempt end-to-end evaluation and cohort aggregation."""

from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import fmean

from .artifacts import json_object
from .register import check_claims, turn_claim

LEGACY_COMPLETION_POLICY = "manifest-status-v1"
COMPLETION_POLICY = "manifest-status-v2"


def outcome(checks, delivery, workflow, runner_status=None, *, completion_policy=COMPLETION_POLICY):
    if completion_policy not in (LEGACY_COMPLETION_POLICY, COMPLETION_POLICY):
        raise ValueError("unknown completion policy")
    reasons = []
    if runner_status in ("failed", "cancelled"):
        return {"status": "failed", "reason": f"runner record reports {runner_status}"}
    if runner_status == "running":
        reasons.append("runner record is unfinished")
    if workflow in ("failed", "cancelled"):
        return {"status": "failed", "reason": f"reviewed workflow {workflow}"}
    if any(c["verdict"] == "fail" for c in checks):
        return {"status": "failed", "reason": "physics tolerance exceeded"}
    if workflow != "completed":
        reasons.append("workflow completion unverified")
    if any(c["verdict"] != "pass" for c in checks):
        reasons.append("incomplete physics evidence")
    reasons.extend(name + " " + value["status"] for name, value in delivery.items()
                   if value["status"] != "present")
    status = delivery["manifest"].get("reported_analysis_status")
    completed = ("complete", "completed", "complete_with_metadata_limitations", "PASS",
                 "complete with qualified model/metadata limitations")
    if completion_policy == COMPLETION_POLICY:
        # Normalize known aliases only; keep the original value in delivery/provenance.
        status = status.strip().casefold() if isinstance(status, str) else None
        completed = tuple(s.casefold() for s in completed) + ("success",)
    if status in ("failed", "cancelled", "incomplete"):
        return {"status": "failed", "reason": "analysis manifest reports " + status}
    if status not in completed:
        reasons.append("analysis completion unverified")
    return {"status": "unknown" if reasons else "success",
            "reason": ", ".join(reasons) or "workflow, physics and required delivery verified"}


def counts(rows):
    totals = Counter(row["status"] for row in rows)
    n = len(rows)
    means = {}
    for field in ("wall_seconds", "attempt_elapsed_seconds", "approval_wait_seconds", "opalx_job_seconds_sum",
                  "mapped_simulations", "identified_simulations", "input_including_cache_tokens", "input_tokens", "output_tokens",
                  "cached_tokens", "parser_repair_iterations", "tool_calls"):
        values = [r["metrics"][field] for r in rows if r.get("metrics", {}).get(field) is not None]
        means[field] = {"measured_attempts": len(values), "mean": fmean(values) if values else None}
    return dict(attempts=n, measured_means=means, successes=totals["success"], failures=totals["failed"],
                unknown=totals["unknown"], confirmed_success_rate=totals["success"]/n,
                possible_success_rate=(totals["success"]+totals["unknown"])/n)


def summarize(path):
    entries = json_object(path.read_bytes()).get("attempts")
    if not isinstance(entries, list) or not entries:
        raise ValueError("cohort needs a nonempty attempts list")
    rows = []
    claims = []
    seen = set()
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise ValueError("each scheduled attempt needs an id")
        ident = entry["id"]
        if ident in seen:
            raise ValueError(f"duplicate attempt id {ident}")
        seen.add(ident)
        claims.append((ident,entry.get("turn_claim")))
        row = {"id": ident, "status": "unknown", "reason": "no score report"}
        if "report" in entry and "failure_reason" in entry:
            raise ValueError(f"{ident}: choose a report or an archived failure reason")
        for field in ("runner", "benchmark"):
            row[field] = entry.get(field, "unspecified")
            if not isinstance(row[field], str):
                raise ValueError(f"{ident}: invalid {field}")
        for field in ("model", "agent_revision", "prompt_sha256", "registered_at"):
            if field in entry:
                row[field] = entry[field]
        if "report" in entry:
            report_path = path.parent / Path(entry["report"])
            try:
                report = json_object(report_path.read_bytes())
            except (OSError, ValueError) as exc:
                row["reason"] = f"unavailable report {entry['report']}: {exc}"
            else:
                if "diagnostic" in report and "end_to_end" not in report:
                    row["reason"] = f"score unavailable: {report['diagnostic']}"
                    rows.append(row)
                    continue
                if report.get("attempt_id") != ident:
                    raise ValueError(f"{ident}: report attempt_id mismatch")
                end = report.get("end_to_end")
                if not isinstance(end, dict) or end.get("status") not in ("success", "failed", "unknown"):
                    raise ValueError(f"{ident}: invalid end_to_end report")
                row.update(status=end["status"], reason=end.get("reason"))
                provenance = report.get("declared_run_provenance", {})
                resource_data = report.get("metrics", {})
                if not isinstance(provenance, dict) or not isinstance(resource_data, dict):
                    raise ValueError(f"{ident}: invalid score report metadata")
                for field in ("model", "agent_revision", "prompt_sha256", "registered_at"):
                    if field in entry and provenance.get(field) != entry[field]:
                        raise ValueError(f"{ident}: report disagrees with registration on {field}")
                labels = {"benchmark": report.get("benchmark"), "runner": provenance.get("runner")}
                values = resource_data.get("values", {})
                if not isinstance(values, dict) or any(
                    v is not None and (type(v) not in (int, float) or not isfinite(v) or v < 0)
                    for v in values.values()
                ):
                    raise ValueError(f"{ident}: invalid metric values")
                evidence = report.get("sources", {}).get("runner_record", {})
                claim = turn_claim(evidence)
                claims.append((ident,claim))
                if entry.get("turn_claim") and claim != entry["turn_claim"]:
                    raise ValueError("report differs from roster turn binding")
                row["telemetry_scope"] = evidence.get("scope")
                row["metrics"] = values
                for field, label in labels.items():
                    if label is not None:
                        if not isinstance(label, str) or row[field] not in ("unspecified", label):
                            raise ValueError(f"{ident}: inconsistent {field}")
                        row[field] = label
        elif "failure_reason" in entry:
            if not isinstance(entry["failure_reason"], str) or not entry["failure_reason"].strip():
                raise ValueError(f"{ident}: supply a reason for a failed attempt")
            row.update(status="failed", reason=entry["failure_reason"])
        rows.append(row)
    check_claims(claims)
    groups = {}
    scopes = {}
    for row in rows:
        groups.setdefault((row["runner"], row["benchmark"]), []).append(row)
        if row.get("telemetry_scope"):
            key = (row["runner"], row["benchmark"], row["telemetry_scope"])
            scopes.setdefault(key, []).append(row)
    return {"schema_version": 1, **counts(rows), "rows": rows,
            "telemetry_groups": [dict(runner=k[0], benchmark=k[1], scope=k[2], **counts(v))
                                 for k, v in scopes.items()],
            "groups": [dict(runner=k[0], benchmark=k[1], **counts(v)) for k, v in groups.items()]}
