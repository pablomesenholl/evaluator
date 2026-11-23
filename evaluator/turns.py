"""Discover runner turns and freeze only evidence attributable to a benchmark."""
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from zoneinfo import ZoneInfo

from .artifacts import digest, json_object
from .capture import counters, timestamp
from .metrics import number


def union_seconds(intervals):
    total, end = 0., float("-inf")
    for start, stop in sorted(intervals):
        if stop < start:
            raise ValueError("reversed timing interval")
        total += max(0., stop - max(start, end))
        end = max(stop, end)
    return total


def fingerprint(obj):
    return digest(json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode())


def prompt_match(message, prompt):
    return bool(prompt and " ".join(prompt.split()) in " ".join(message.split()))


def rollouts(source, session):
    if source:
        return [source]
    base = Path(os.getenv("CODEX_HOME") or Path.home()/".codex")
    return sorted(p for folder in ("sessions", "archived_sessions")
                  for p in (base/folder).rglob("rollout-*.jsonl")
                  if not session or p.name.endswith(f"-{session}.jsonl"))


def codex_turns(path, session, run, prompt, selected=None):
    metadata = {}
    active = set()
    rows = {}
    with path.open("rb") as stream:
        for raw in stream:
            if not raw.strip():
                continue
            event = json.loads(raw)
            v = event["payload"]
            kind, sub = event["type"], v.get("type")
            if kind == "session_meta":
                metadata = v
                if metadata.get("forked_from_id") or (session and metadata.get("id") != session):
                    return []
                continue
            tid = v.get("turn_id")
            if kind == "event_msg" and sub == "task_started" and tid:
                active.add(tid)
                if tid in rows:
                    raise ValueError(f"repeated turn start {tid}")
                rows[tid] = dict(turn_id=tid, start=timestamp(event["timestamp"]).timestamp(),
                                 prompt_match=False, run_mentioned=False, calls=set(), responses={},
                                 cumulative={}, models=set(), sha=hashlib.sha256(), ambiguous_calls=False,
                                 response_coverage=True, duplicates=0)
            if not tid and len(active) == 1:
                tid = next(iter(active))
            if not tid and len(active) > 1 and sub in ("function_call","custom_tool_call"):
                for key in active:
                    rows[key]["ambiguous_calls"] = True
            if tid not in rows or (selected and tid not in selected):
                if sub in ("task_complete","turn_aborted"):
                    active.discard(tid)
                continue
            row = rows[tid]
            row["sha"].update(raw)
            if run and run.name.encode() in raw:
                row["run_mentioned"] = True
            if sub == "user_message" or (sub == "message" and v.get("role") == "user"):
                content = v.get("message") or v.get("content", [])
                if isinstance(content, list):
                    content = " ".join(x.get("text","") for x in content if isinstance(x,dict))
                row["prompt_match"] |= prompt_match(content, prompt)
            if kind == "turn_context" and v.get("model"):
                row["models"].add(v["model"])
            if kind == "event_msg" and sub in ("task_complete","turn_aborted"):
                active.discard(tid)
                row.update(stop=timestamp(event["timestamp"]).timestamp(),
                           status="cancelled" if sub == "turn_aborted" else "completed")
            if kind == "response_item" and sub in ("function_call","custom_tool_call"):
                if v.get("call_id"):
                    row["calls"].add(v["call_id"])
                else:
                    row["ambiguous_calls"] = True
            if selected is None:
                continue
            turn_total = None
            if kind == "token_usage_record":
                if (v.get("thread_id", metadata.get("id")) != metadata.get("id")
                        or v.get("session_id", metadata.get("id")) != metadata.get("id")):
                    raise ValueError("foreign session in token record")
                if not v.get("turn_id"):
                    raise ValueError("missing turn ID in usage record")
                rid = v.get("response_id")
                turn_total = v.get("turn_token_usage")
                if v.get("usage") is None:
                    row["response_coverage"] = False
                else:
                    if not isinstance(rid, str) or not rid:
                        raise ValueError("missing response ID for per-response usage")
                    usage = counters(v["usage"])
                    if rid in row["responses"]:
                        if row["responses"][rid] != usage:
                            raise ValueError("conflicting duplicate response")
                        row["duplicates"] += 1
                        continue
                    row["responses"][rid] = usage
            elif kind == "event_msg" and sub == "token_count" and v.get("turn_id"):
                turn_total = (v.get("info") or {}).get("turn_token_usage")
            if turn_total is not None:
                current = counters(turn_total)
                if any(current[k] < row["cumulative"][k] for k in current.keys() & row["cumulative"].keys()):
                    raise ValueError("decreasing turn counters")
                row["cumulative"] = current
    if not metadata.get("id"):
        return []
    for row in rows.values():
        row.update(session_id=metadata["id"], cwd=metadata.get("cwd"), source=str(path),
                   observed_git_commit=(metadata.get("git") or {}).get("commit_hash"))
    return list(rows.values())


def db_path(source):
    return source or Path.home()/".minimax/v2/sqlite/runtime-state.sqlite"


def mini_candidates(db, session, run, prompt):
    sql = """SELECT m.session_id,m.turn_id,min(m.created_at_ms),s.workspace_dir
             FROM local_runtime_message_rows m LEFT JOIN local_runtime_sessions s USING(session_id)
             WHERE m.role='user' AND m.turn_id IS NOT NULL"""
    args = []
    if session:
        sql += " AND m.session_id=?"
        args.append(session)
    rows = []
    for sid, tid, start, cwd in db.execute(sql+" GROUP BY m.session_id,m.turn_id", args):
        evidence = db.execute("SELECT role,data_json FROM local_runtime_message_rows WHERE session_id=? AND turn_id=?",
                              (sid,tid))
        match = mention = False
        for role, raw in evidence:
            mention |= bool(run and run.name in raw)
            if role == "user":
                match |= prompt_match(str(json.loads(raw).get("msg_content","")),prompt)
        rows.append(dict(session_id=sid, turn_id=tid, start=start/1000, cwd=cwd,
                         prompt_match=match, run_mentioned=mention))
    return rows


def candidates(runner, session, source, run):
    prompt_path = run/"prompt/input-prompt.md"
    prompt = prompt_path.read_text().strip() if prompt_path.is_file() else ""
    if runner == "codex":
        rows = [row for p in rollouts(source, session) for row in codex_turns(p,session,run,prompt)]
    else:
        with closing(sqlite3.connect(db_path(source).resolve().as_uri()+"?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            rows = mini_candidates(db,session,run,prompt)
    keys = ("session_id","turn_id","start","cwd","prompt_match","run_mentioned")
    return [{**{k:r.get(k) for k in keys}, "started_utc":datetime.fromtimestamp(r["start"],timezone.utc).isoformat()}
            for r in sorted(rows,key=lambda r:r["start"],reverse=True)]


def sum_complete(parts):
    return {k:sum(p[k] for p in parts) for k in set.intersection(*(set(p) for p in parts))} if parts else {}


def codex_measure(path, sid, tids):
    rows = [r for r in codex_turns(path,sid,None,"",set(tids)) if r["turn_id"] in tids]
    if {r["turn_id"] for r in rows} != set(tids):
        raise ValueError("unknown turn or session identity mismatch")
    parts, intervals, evidence = [], [], []
    models, response_ids = set(), set()
    for r in rows:
        if "stop" not in r:
            raise ValueError("selected Codex turn is unfinished")
        responses = r["responses"]
        if response_ids.intersection(responses):
            raise ValueError("response ID appears in multiple turns")
        response_ids.update(responses)
        sums = sum_complete(list(responses.values()))
        cumulative = r["cumulative"]
        if not r["response_coverage"]:
            sums = {}
        if any(sums[k] != cumulative[k] for k in sums.keys() & cumulative.keys()):
            raise ValueError("response totals disagree with turn counters")
        usage = {**sums, **cumulative}
        if not usage:
            raise ValueError("turn has no attributable usage")
        if responses and r["response_coverage"]:
            usage["model_responses"] = len(responses)
        if not r["ambiguous_calls"]:
            usage["tool_calls"] = len(r["calls"])
        parts.append(usage)
        models.update(r["models"])
        intervals.append((r["start"],r["stop"]))
        evidence.append((r["turn_id"],r["sha"].hexdigest()))
    result = sum_complete(parts)
    if "input_tokens" in result:
        result["input_including_cache_tokens"] = result["input_tokens"]
    result.update(response_ids_by_turn={r["turn_id"]:sorted(r["responses"]) for r in rows},
                  models=sorted(models), status="cancelled" if any(r["status"]=="cancelled" for r in rows) else "completed",
                  timing_basis="runner_events", source_sha256=fingerprint(evidence))
    duplicates = sum(r["duplicates"] for r in rows)
    if duplicates:
        result["deduplicated_response_rows"] = duplicates
    if rows[0]["observed_git_commit"]:
        result["observed_git_commit"] = rows[0]["observed_git_commit"]
    return result, intervals


def mini_measure(path, sid, tids):
    fields = ("input_tokens","output_tokens","reasoning_tokens","cached_tokens","cache_write_tokens")
    parts, intervals, evidence, models = [], [], [], set()
    row_ids = {}
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("BEGIN")
        for tid in tids:
            args = (sid,tid)
            rows = db.execute("""SELECT id,model,input_tokens,output_tokens,reasoning_tokens,cache_read_tokens,
                cache_write_tokens,raw FROM local_runtime_token_usage WHERE session_id=? AND turn_id=? ORDER BY id""",args)
            usages = []
            row_ids[tid] = []
            for ident,model,*rest in rows:
                values, raw = rest[:-1], rest[-1]
                usage = {k:number(v,k,True) for k,v in zip(fields,values) if v is not None}
                provider = json.loads(raw) if raw else {}
                if isinstance(provider,dict) and all(k in usage and provider.get(native)==usage[k]
                        for k,native in zip(("input_tokens","output_tokens","cached_tokens","cache_write_tokens"),
                                            ("input","output","cacheRead","cacheWrite"))):
                    inclusive = sum(usage[k] for k in ("input_tokens","cached_tokens","cache_write_tokens"))
                    if provider.get("totalTokens") == inclusive + usage["output_tokens"]:
                        usage.update(input_including_cache_tokens=inclusive,total_tokens=provider["totalTokens"])
                row_ids[tid].append(ident)
                usages.append(usage)
                evidence.append((tid,ident,model,usage,fingerprint(raw)))
                if model:
                    models.add(model)
            if db.execute("SELECT 1 FROM local_runtime_token_usage WHERE session_id=? AND turn_id IS NULL LIMIT 1",
                          (sid,)).fetchone():
                raise ValueError("session contains usage without a turn ID")
            if not usages:
                raise ValueError(f"no MiniMax usage for turn {tid} in session {sid}")
            part = sum_complete(usages)
            part["model_responses"] = len(usages)
            starts, stops, calls = [], [], []
            for ident,role,ms,raw in db.execute("""SELECT id,role,created_at_ms,data_json FROM local_runtime_message_rows
                    WHERE session_id=? AND turn_id=? ORDER BY id""",args):
                evidence.append((tid,ident,role,ms,fingerprint(raw)))
                if role == "user":
                    starts.append(ms/1000)
                if role == "assistant":
                    stops.append(ms/1000)
                    calls.append(json.loads(raw).get("tool_calls"))
            if starts and stops:
                intervals.append((min(starts),max(stops)))
            if calls and any(isinstance(c,list) for c in calls) and all(c is None or isinstance(c,list) for c in calls):
                part["tool_calls"] = sum(len(c or []) for c in calls)
            parts.append(part)
    return dict(sum_complete(parts), usage_row_ids_by_turn=row_ids, models=sorted(models),timing_basis="estimated_from_messages",
                source_sha256=fingerprint(evidence)), intervals


def approval_seconds(audit, sid, intervals):
    audit_data = json_object(audit.read_bytes())
    if audit_data.get("format") == "approval-events-v1":
        if audit_data.get("session_id") != sid or audit_data.get("complete") is not True:
            raise ValueError("approval event log needs complete coverage for the selected session")
        start = timestamp(audit_data["start"]).timestamp()
        stop = timestamp(audit_data["end"]).timestamp()
        if any(a < start or b > stop for a,b in intervals):
            raise ValueError("approval log does not cover selected turns")
        events = {}
        for event in audit_data["events"]:
            key = event["request_id"]
            state = event["type"]
            if not key or state not in ("requested", "resolved"):
                raise ValueError("invalid approval event")
            value = timestamp(event["timestamp"]).timestamp()
            pair = events.setdefault(key,{})
            if pair.setdefault(state,value) != value:
                raise ValueError("conflicting approval event")
        spans = []
        for pair in events.values():
            if set(pair) != {"requested","resolved"} or pair["resolved"] < pair["requested"]:
                raise ValueError("unpaired approval events")
            spans.append((pair["requested"],pair["resolved"]))
        return clipped_wait(spans, intervals)
    records = [v for v in audit_data["sessions"].values() if v.get("session_id")==sid]
    if len(records)!=1:
        raise ValueError("approval audit needs one matching session")
    record = records[0]
    # Older audits lack explicit coverage dates. Their elapsed span identifies
    # a dedicated turn only when the measured runner endpoints agree.
    elapsed = number(record.get("elapsed_seconds"), "audit elapsed_seconds")
    if len(intervals) != 1 or abs(intervals[0][1]-intervals[0][0]-elapsed) > 0.01:
        raise ValueError("approval audit needs explicit coverage for these turns")
    waits = {}
    for request in record["approval_requests"]:
        def instant(key):
            dt = datetime.fromisoformat(request[key])
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=ZoneInfo("Europe/Zurich"))
            return dt.timestamp()
        pair = instant("start_cet"), instant("end_cet")
        ident = request["request_id"]
        if not ident or not request.get("decision") or pair[1]<pair[0] or waits.setdefault(ident,pair)!=pair:
            raise ValueError("incomplete or conflicting approval event pair")
    audited = number(record.get("approval_wait_seconds"),"audit wait")
    if abs(sum(b-a for a,b in waits.values())-audited)>.01:
        raise ValueError("approval intervals disagree with audit total")
    if any(a < intervals[0][0]-.01 or b > intervals[0][1]+.01 for a,b in waits.values()):
        raise ValueError("approval audit is outside the selected turn")
    return clipped_wait(waits.values(), intervals)


def clipped_wait(waits, intervals):
    return union_seconds([(max(a,c), min(b,d)) for a,b in waits for c,d in intervals if max(a,c)<min(b,d)])


def bind(args):
    run = args.run.resolve(strict=True)
    if not run.is_dir():
        raise ValueError("expected a run directory")
    items = candidates(args.runner,args.session_id,args.source,run)
    if args.turn_id:
        if not args.session_id or len(set(args.turn_id)) != len(args.turn_id):
            raise ValueError("explicit turns require one session and distinct IDs")
        chosen = [r for r in items if r["turn_id"] in args.turn_id]
        if len(chosen)!=len(args.turn_id):
            raise ValueError("selected turn missing or ambiguous in session")
    else:
        chosen = [r for r in items if r["run_mentioned"] and r["prompt_match"] and r["cwd"]
                  and Path(r["cwd"]).resolve() in run.parents]
        if len(chosen)!=1 or sum(r["run_mentioned"] for r in items) != 1:
            raise ValueError("no unique turn with matching run, prompt and workspace; inspect sessions and select explicitly")
    sid = chosen[0]["session_id"]
    tids = sorted(r["turn_id"] for r in chosen)
    if args.runner == "codex":
        paths = rollouts(args.source,sid)
        if len(paths)!=1:
            raise ValueError("ambiguous Codex rollout")
        result, intervals = codex_measure(paths[0],sid,tids)
    else:
        result, intervals = mini_measure(db_path(args.source),sid,tids)
    if len(intervals)==len(tids):
        result["wall_seconds"] = union_seconds(intervals)
        result["attempt_elapsed_seconds"] = max(b for _,b in intervals)-min(a for a,_ in intervals)
        if args.approval_audit:
            result["approval_wait_seconds"] = approval_seconds(args.approval_audit,sid,intervals)
            result["approval_audit_sha256"] = digest(args.approval_audit.read_bytes())
    elif args.approval_audit:
        raise ValueError("missing turn timing boundaries for approval attribution")
    result["coverage_notes"] = []
    if result.get("deduplicated_response_rows"):
        result["coverage_notes"].append(f"Ignored {result['deduplicated_response_rows']} repeated response records.")
    absent = [k for k in ("input_tokens", "output_tokens", "reasoning_tokens", "cached_tokens",
                          "cache_write_tokens", "input_including_cache_tokens") if k not in result]
    if absent:
        result["coverage_notes"].append("Missing or unverified counters: " + ", ".join(absent))
    if "approval_wait_seconds" not in result:
        result["coverage_notes"].append("Approval wait unavailable without paired events and coverage.")
    if len(intervals) != len(tids):
        result["coverage_notes"].append("Some selected turns lack timing boundaries.")
    return dict(result,format="runner-metrics-v1",scope="selected_turns",attempt_id=args.id or run.name,
                selection="explicit" if args.turn_id else "unique_evidence",
                run_id=run.name,runner=args.runner,session_id=sid,turn_ids=tids,selection_evidence=chosen,
                accounting=args.runner+"_turns",turn_intervals=intervals)


def read_binding(path):
    data = json_object(path.read_bytes())
    keys = ("runner", "run_id", "attempt_id", "session_id", "source_sha256")
    tids = data.get("turn_ids")
    if (data.get("format") != "runner-metrics-v1" or data.get("scope") != "selected_turns"
            or any(not isinstance(data.get(k), str) or not data[k] for k in keys)
            or not isinstance(tids,list) or not tids or not all(isinstance(t,str) and t for t in tids)
            or len(set(tids)) != len(tids)):
        raise ValueError("invalid turn binding")
    return data
