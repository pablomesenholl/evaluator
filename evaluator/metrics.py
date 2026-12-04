"""Resource and workflow measurements from explicitly mapped post-run evidence."""

import math
import re

from .artifacts import digest, json_object

COUNTERS = ("input_including_cache_tokens", "input_tokens", "output_tokens", "cached_tokens", "cache_write_tokens", "reasoning_tokens", "total_tokens",
            "model_requests", "model_responses", "tool_calls", "tool_errors")
BAD = (ValueError, OSError, KeyError, TypeError, OverflowError)
INPUT_REPAIR_FIELDS = ("validation_layer2_input_repair_iterations", "validation_layer3_input_repair_iterations",
                       "validation_layer4_input_repair_iterations", "other_validation_input_repair_iterations",
                       "runtime_detected_input_repair_iterations", "other_validation_repaired_inputs",
                       "total_lattice_input_repair_iterations", "lattice_input_required_repair")


def number(value, key, integer=False):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{key} must be a finite nonnegative number")
    if integer and type(value) is not int:
        raise ValueError(f"{key} must be an integer")
    return value


def runner_metrics(obj, session):
    result = {}
    if session is not None:
        record = obj["sessions"][session]
        if not isinstance(record, dict):
            raise ValueError("invalid audit session")
        usage = record["usage"]
        tools = record["tool_counts"]
        if not isinstance(usage, dict) or not isinstance(tools, dict):
            raise ValueError("invalid session usage or tool counts")
        result.update(wall_seconds=record["elapsed_seconds"], input_tokens=usage.get("input_tokens"),
                      output_tokens=usage.get("output_tokens"), cached_tokens=usage.get("cache_read_tokens"),
                      approval_wait_seconds=record.get("approval_wait_seconds"),
                      model_responses=usage.get("responses"),
                      tool_calls=sum(number(n, "tool count", True) for n in tools.values()))
    elif "model_usage" in obj:
        result.update(wall_seconds=obj.get("elapsed_seconds"), model_requests=obj.get("model_requests"),
                      tool_calls=obj.get("tool_calls"), tool_errors=obj.get("tool_error_count"))
        calls = obj["model_usage"]
        if not isinstance(calls, list) or not all(isinstance(r, dict) for r in calls):
            raise ValueError("invalid model_usage rows")
        requests = result["model_requests"]
        if requests is not None:
            number(requests, "model_requests", True)
        result["model_responses"] = len(calls)
        ids = [r.get("request") for r in calls]
        complete = (requests == len(calls) and all(type(i) is int for i in ids)
                    and sorted(ids) == list(range(1, len(calls)+1)))
        for source, dest in (("prompt_tokens", "input_tokens"), ("output_tokens", "output_tokens"),
                             ("cached_tokens", "cached_tokens"), ("reasoning_tokens", "reasoning_tokens"),
                             ("total_tokens", "total_tokens")):
            if complete and all(r.get("available") is not False and r.get(source) is not None for r in calls):
                result[dest] = sum(number(r[source], source, True) for r in calls)
    else:
        if obj.get("format") != "runner-metrics-v1":
            raise ValueError("expected runner-metrics-v1, Python-agent run record, or --telemetry-session")
        result = {key: obj.get(key) for key in ("wall_seconds", "attempt_elapsed_seconds", "approval_wait_seconds", *COUNTERS)}
    return {key: number(value, key, key in COUNTERS) for key, value in result.items() if value is not None}


def timer_seconds(data):
    text = data.decode()
    # Backend logs print a named Wall tot. Serial timing.dat also has a multi-column
    # max/min/avg table below its single-value total row.
    values = re.findall(r"(?m)^\s*(?:Timings>\s*)?mainTimer\.+\s+Wall tot\s*=\s*(\S+)\s*$", text)
    if not values and re.search(r"(?m)^\s*ranks\s+Wall tot\s*$", text):
        values = re.findall(r"(?m)^\s*mainTimer\.+[ \t]+1[ \t]+(\S+)[ \t]*$", text)
    if len(values) != 1:
        raise ValueError("expected one OPALX mainTimer Wall tot")
    return number(float(values[0]), "mainTimer")


def parser_result(data):
    text = data.decode().strip()
    if text.startswith("─") and "Result:" in text.splitlines()[0]:
        text = text.partition("\n")[2].strip().rstrip("─").rstrip()
    record = json_object(text)
    if (record.get("mode") != "parse-only" or type(record.get("success")) is not bool
            or not isinstance(record.get("input_digest"), str) or not record["input_digest"]):
        raise ValueError("expected a native parse-only result and input digest")
    return record["success"], record["input_digest"]


class CaptureMismatch(ValueError):
    """A valid telemetry record belongs to a different attempt."""


def input_repair_metrics(artifacts, parser_repairs, ident):
    """Count explicitly reviewed lattice-input changes; never infer them from text hits.

    Layer 1 is already covered by parser_chains. Layers 2–4 need reviewed evidence
    because their checks can be ad hoc. A reviewed empty event list establishes zero;
    an absent/incomplete review does not. Original inputs and histories stay untouched.
    """
    review = json_object(artifacts.read("input_repair_review"))
    if (review.get("schema_version") != 1 or review.get("review_status") != "complete"
            or review.get("scope") != "lattice_input_only" or review.get("run_id") != artifacts.root.name
            or (ident is not None and review.get("attempt_id") != ident)):
        raise ValueError("need a completed lattice-input review for this run/attempt")
    sources, events = review.get("sources"), review.get("repairs")
    if not isinstance(sources, dict) or not sources or not isinstance(events, list):
        raise ValueError("input repair review needs evidence sources and a repairs list")
    for i, (path, expected) in enumerate(sources.items()):
        if digest(artifacts.read_run_file(f"input_repair_evidence/{i}", path)) != expected:
            raise ValueError(f"input repair evidence changed: {path}")
    seen, lineages, layers = set(), set(), {2: 0, 3: 0, 4: 0}
    runtime = 0
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("invalid input repair event")
        key, layer = event.get("id"), event.get("layer")
        evidence, affected = event.get("evidence"), event.get("affected_inputs")
        before, after = event.get("before_digest"), event.get("after_digest")
        if (not isinstance(key, str) or not key or key in seen or type(layer) is not int or layer not in layers
                or event.get("kind") != "lattice_input_change" or event.get("parser_repair_already_counted") is not False
                or event.get("detected_at") not in ("validation", "runtime")
                or not isinstance(event.get("input_lineage"), str) or not event["input_lineage"]
                or not isinstance(evidence, list) or not evidence or any(p not in sources for p in evidence)
                or not isinstance(affected, list) or not affected or any(p not in sources for p in affected)
                or not all(isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) for v in (before, after))
                or before == after):
            raise ValueError("input repairs need unique layer-2/3/4 events, changed digests and bound evidence; parser repairs cannot be counted twice")
        seen.add(key)
        lineages.add(event["input_lineage"])
        layers[layer] += 1
        runtime += int(event["detected_at"] == "runtime")
    total = parser_repairs + len(events) if parser_repairs is not None else None
    return dict(validation_layer2_input_repair_iterations=layers[2],
                validation_layer3_input_repair_iterations=layers[3],
                validation_layer4_input_repair_iterations=layers[4],
                other_validation_input_repair_iterations=len(events),
                runtime_detected_input_repair_iterations=runtime,
                other_validation_repaired_inputs=len(lineages),
                total_lattice_input_repair_iterations=total,
                lattice_input_required_repair=int(total > 0) if total is not None else None)


def verify_capture(record, ident, provenance):
    if record.get("session_id") and provenance.get("session_id") and record["session_id"] != provenance["session_id"]:
        raise CaptureMismatch("telemetry session_id differs from mapped session")
    if record.get("attempt_id") is not None and record["attempt_id"] != ident:
        raise CaptureMismatch("telemetry attempt_id differs from the scored attempt")
    if record.get("runner") and provenance.get("runner"):
        if str(record["runner"]).casefold() != provenance["runner"].casefold():
            raise CaptureMismatch("telemetry runner differs from the scored attempt")
    if record.get("models") and provenance.get("model") and record["models"] != [provenance["model"]]:
        raise CaptureMismatch("observed session models differ from registered model")
    if record.get("observed_git_commit") and provenance.get("agent_revision"):
        if record["observed_git_commit"] != provenance["agent_revision"]:
            raise CaptureMismatch("observed rollout revision differs from registered agent revision")


def collect(artifacts, mapping, telemetry, session, *, ident=None, provenance=None, verify_run=True):
    metrics = dict.fromkeys(("wall_seconds", "attempt_elapsed_seconds", "approval_wait_seconds", *COUNTERS,
                             "opalx_job_seconds_sum", "opalx_timed_subtotal_seconds", "identified_simulations", "mapped_simulations", "parser_attempts",
                             "parser_unsuccessful", "parser_repair_iterations"))
    diagnostics = []
    runner_status = None
    if telemetry or artifacts.has("runner_record"):
        try:
            if telemetry:
                raw = telemetry.read_bytes()
                artifacts.sources["runner_record"] = {"filename": telemetry.name, "sha256": digest(raw)}
            else:
                raw = artifacts.read("runner_record")
            if session is not None:
                artifacts.sources["runner_record"]["session_key"] = session
            record = json_object(raw)
            if record.get("format") == "runner-metrics-v1":
                verify_capture(record, ident, provenance or {})
                if record.get("scope") == "selected_turns":
                    from .register import turn_claim
                    turn_claim(record)
                    if not record.get("run_id") or not record.get("attempt_id"):
                        raise CaptureMismatch("bound capture lacks a run or attempt ID")
                    if mapping.get("run_id", artifacts.root.name) != record["run_id"] and verify_run:
                        raise CaptureMismatch("capture belongs to another run")
                for field in ("session_id", "scope", "accounting", "source_sha256", "turn_ids", "timing_basis", "coverage_notes", "approval_audit_sha256", "runner", "models", "observed_git_commit"):
                    if field in record:
                        artifacts.sources["runner_record"][field] = record[field]
            if session is not None:
                selected = record["sessions"][session]
                if not isinstance(selected, dict):
                    raise ValueError("invalid audit session")
                verify_capture(selected, ident, provenance or {})
            if session is not None or record.get("scope") == "selected_session":
                artifacts.sources["runner_record"]["scope"] = "session-wide"
            metrics.update(runner_metrics(record, session))
            if session is None and record.get("status") in ("running", "completed", "failed", "cancelled"):
                runner_status = record["status"]
        except CaptureMismatch:
            raise
        except BAD as exc:
            diagnostics.append(f"runner_record: {exc}")
    timings = mapping.get("opalx_timings")
    per_job = {}
    inventory = mapping.get("opalx_jobs")
    if timings is not None or inventory is not None:
        try:
            timings = {} if timings is None else timings
            jobs = list(timings) if inventory is None else inventory
            if (not isinstance(timings, dict) or not isinstance(jobs, list)
                    or not all(isinstance(j, str) and j for j in jobs)
                    or len(set(jobs)) != len(jobs) or set(timings) - set(jobs)):
                raise ValueError("invalid OPALX job inventory")
            metrics["identified_simulations"] = len(jobs)
            seen = set()
            for job in jobs:
                try:
                    if job not in timings:
                        raise ValueError("no timing record")
                    role = "timing/" + job
                    data = artifacts.read_run_file(role, timings[job])
                    canonical = artifacts.sources[role]["path"]
                    if canonical in seen:
                        raise ValueError("duplicate timing path")
                    seen.add(canonical)
                    per_job[job] = timer_seconds(data)
                except BAD as exc:
                    diagnostics.append(f"timing/{job}: {exc}")
            metrics["mapped_simulations"] = len(per_job)
            if per_job or not jobs:
                metrics["opalx_timed_subtotal_seconds"] = math.fsum(per_job.values())
            if len(per_job) == len(jobs) and not mapping.get("opalx_inventory_incomplete"):
                metrics["opalx_job_seconds_sum"] = metrics["opalx_timed_subtotal_seconds"]
        except BAD as exc:
            diagnostics.append(f"opalx_timings: {exc}")
    chains = mapping.get("parser_chains")
    if chains is not None:
        try:
            if not isinstance(chains, list):
                raise ValueError("expected a list of ordered parser chains")
            seen = set()
            unsuccessful = repairs = 0
            for i, chain in enumerate(chains):
                if not isinstance(chain, list) or not chain:
                    raise ValueError("each parser chain must be a nonempty list")
                previous = None
                for j, path in enumerate(chain):
                    role = f"parser/{i}/{j}"
                    current = parser_result(artifacts.read_run_file(role, path))
                    canonical = artifacts.sources[role]["path"]
                    if canonical in seen:
                        raise ValueError("duplicate parser record")
                    seen.add(canonical)
                    if previous and not previous[0] and previous[1] != current[1]:
                        repairs += 1
                    unsuccessful += int(not current[0])
                    previous = current
            metrics.update(parser_attempts=len(seen), parser_unsuccessful=unsuccessful,
                           parser_repair_iterations=repairs)
        except BAD as exc:
            diagnostics.append(f"parser_chains: {exc}")
    if artifacts.has("input_repair_review"):
        metrics.update(dict.fromkeys(INPUT_REPAIR_FIELDS))
        try:
            metrics.update(input_repair_metrics(artifacts, metrics["parser_repair_iterations"], ident))
        except BAD as exc:
            diagnostics.append(f"input_repair_review: {exc}")
    coverage = {"identified": metrics["identified_simulations"], "timed": metrics["mapped_simulations"],
                "basis": "execution_records" if inventory is not None else
                         ("declared_mapping" if timings is not None else "unavailable"),
                "unresolved_execution_records": bool(mapping.get("opalx_inventory_incomplete"))}
    return {"values": metrics, "runner_status": runner_status, "opalx_jobs_seconds": per_job,
            "opalx_coverage": coverage, "diagnostics": diagnostics}
