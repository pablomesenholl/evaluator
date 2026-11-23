"""Export aggregate telemetry for one explicitly identified runner session."""

from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import UUID

from .metrics import number

CODEX_FIELDS = {
    "input_tokens": "input_tokens", "output_tokens": "output_tokens",
    "cached_input_tokens": "cached_tokens", "reasoning_output_tokens": "reasoning_tokens",
    "total_tokens": "total_tokens", "cache_write_input_tokens": "cache_write_tokens",
}


def timestamp(value):
    # Python 3.10's fromisoformat does not accept a trailing Z.
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("expected timestamp with timezone")
    return dt


def codex_file(session):
    uid = str(UUID(session))
    base = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    paths = [p for folder in ("sessions", "archived_sessions")
             for p in (base / folder).rglob(f"rollout-*-{uid}.jsonl")]
    if len(paths) != 1:
        raise ValueError(f"found {len(paths)} matching rollouts; select one with --source")
    return paths[0]


def counters(obj):
    if not isinstance(obj, dict):
        raise ValueError("malformed Codex usage counters")
    return {target: number(obj[key], key, True) for key, target in CODEX_FIELDS.items()
            if obj.get(key) is not None}


def codex(path, session):
    latest = {}
    responses = {}
    calls = set()
    models = set()
    metadata = None
    start = finish = status = None
    has_tool_ids = True
    sha = hashlib.sha256()
    with path.open("rb") as stream:
        for index, line in enumerate(stream, 1):
            sha.update(line)
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError:
                raise ValueError(f"invalid rollout JSON at line {index}") from None
            if not isinstance(event, dict) or not isinstance(event.get("payload"), dict):
                raise ValueError(f"invalid rollout record at line {index}")
            kind, payload = event.get("type"), event["payload"]
            subtype = payload.get("type")
            usage = None
            if kind == "session_meta":
                if payload.get("id") != session or payload.get("forked_from_id"):
                    raise ValueError("rollout session mismatch or inherited fork history")
                metadata = payload
            elif kind == "turn_context" and isinstance(payload.get("model"), str):
                models.add(payload["model"])
            elif kind == "token_usage_record":
                if payload.get("thread_id", session) != session:
                    raise ValueError("rollout contains usage from another thread")
                rid = payload.get("response_id")
                if not isinstance(rid, str) or not rid:
                    raise ValueError("missing response ID in token_usage_record")
                current = counters(payload.get("usage"))
                if rid in responses and responses[rid] != current:
                    raise ValueError("inconsistent repeated response usage")
                if rid in responses:
                    continue
                responses[rid] = current
                usage = payload.get("thread_token_usage")
            elif kind == "event_msg" and subtype == "token_count":
                info = payload.get("info")
                if isinstance(info, dict):
                    usage = info.get("total_token_usage")
            elif kind == "event_msg" and subtype == "task_started":
                start = start or timestamp(event["timestamp"])
                status, finish = "running", None
            elif kind == "event_msg" and subtype in ("task_complete", "turn_aborted"):
                status = "completed" if subtype == "task_complete" else "cancelled"
                finish = timestamp(event["timestamp"])
            elif kind == "response_item" and subtype in ("function_call", "custom_tool_call"):
                if isinstance(payload.get("call_id"), str):
                    calls.add(payload["call_id"])
                else:
                    has_tool_ids = False
            if usage is not None:
                current = counters(usage)
                if any(current[k] < latest[k] for k in latest.keys() & current.keys()):
                    raise ValueError("cumulative Codex usage decreased; session total is ambiguous")
                latest = current
    if metadata is None:
        raise ValueError("missing session_meta; cannot verify session identity")
    common = set(CODEX_FIELDS.values()) if responses else set()
    for response in responses.values():
        common.intersection_update(response)
    sums = {k: sum(v[k] for v in responses.values()) for k in common}
    if any(sums[k] > latest[k] for k in sums.keys() & latest.keys()):
        raise ValueError("response usage exceeds the final thread counters")
    result = dict(latest or sums)
    if not result:
        raise ValueError("session has no recorded token usage")
    if responses and (not latest or ("total_tokens" in sums and sums["total_tokens"] == latest.get("total_tokens"))):
        result["model_responses"] = len(responses)
    if has_tool_ids:
        result["tool_calls"] = len(calls)
    if status:
        result["status"] = status
    if start and finish:
        result["wall_seconds"] = number((finish-start).total_seconds(), "wall_seconds")
    git = metadata.get("git")
    if isinstance(git, dict) and isinstance(git.get("commit_hash"), str):
        result["observed_git_commit"] = git["commit_hash"]
    return dict(result, models=sorted(models), source_sha256=sha.hexdigest(),
                accounting="codex_thread_cumulative" if latest else "codex_unique_responses")


def minimax(path, session):
    uri = path.resolve().as_uri() + "?mode=ro"
    db = sqlite3.connect(uri, uri=True)
    fields = {"input_tokens": "input_tokens", "output_tokens": "output_tokens",
              "reasoning_tokens": "reasoning_tokens", "cache_read_tokens": "cached_tokens",
              "cache_write_tokens": "cache_write_tokens"}
    try:
        db.execute("BEGIN")
        rows = db.execute("SELECT model, input_tokens, output_tokens, reasoning_tokens, "
                          "cache_read_tokens, cache_write_tokens FROM local_runtime_token_usage "
                          "WHERE session_id=?", (session,)).fetchall()
        if not rows:
            raise ValueError("no MiniMax usage rows for this session ID")
        result = {"model_responses": len(rows), "models": sorted({r[0] for r in rows if r[0]}),
                  "accounting": "minimax_session_usage_rows"}
        for i, name in enumerate(fields.values(), 1):
            if all(r[i] is not None for r in rows):
                result[name] = sum(number(r[i], name, True) for r in rows)
        start, finish = db.execute(
            "SELECT min(CASE WHEN role='user' THEN created_at_ms END), "
            "max(CASE WHEN role='assistant' THEN created_at_ms END) "
            "FROM local_runtime_message_rows WHERE session_id=?", (session,)).fetchone()
        if start is not None and finish is not None:
            result["wall_seconds"] = number((finish-start)/1000, "wall_seconds")
        calls, covered, assistants = db.execute(
            "SELECT sum(coalesce(json_array_length(data_json,'$.tool_calls'),0)), count(json_type(data_json,'$.tool_calls')), count(*) "
            "FROM local_runtime_message_rows WHERE session_id=? AND role='assistant'", (session,)).fetchone()
        if covered and assistants:
            result["tool_calls"] = calls
        return result
    finally:
        db.close()


def export(runner, session, attempt, path=None):
    if runner == "codex":
        result = codex(path or codex_file(session), session)
    else:
        try:
            result = minimax(path or Path.home()/".minimax/v2/sqlite/runtime-state.sqlite", session)
        except sqlite3.Error as exc:
            raise ValueError(f"MiniMax session database: {exc}") from exc
    return dict(result, format="runner-metrics-v1", runner=runner, session_id=session,
                attempt_id=attempt, scope="selected_session")
