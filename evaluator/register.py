"""Register attempts atomically in an evaluator-owned cohort roster."""

from datetime import datetime, timezone
import sqlite3
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile

from .artifacts import digest, json_object


def write_json(path, data, *, replace=False):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        temporary.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")
        if replace:
            os.replace(temporary, path)
        else:
            os.link(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def lookup(roster, ident):
    entries = roster.get("attempts")
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("expected a cohort attempts list")
    matches = [e for e in entries if e.get("id") == ident]
    if len(matches) > 1:
        raise ValueError(f"duplicate attempt ID {ident}")
    return matches[0] if matches else None


def entry(path, ident):
    found = lookup(json_object(path.read_bytes()), ident)
    if found is None:
        raise ValueError(f"attempt {ident} is not registered in {path}")
    return found


def register(args):
    ident = args.id
    if Path(ident).name != ident or ident in ("", ".", ".."):
        raise ValueError("supply a nonempty attempt ID without path separators")
    report = args.report or f"{ident}.score.json"
    path = args.cohort.resolve()
    new = dict(id=ident, runner=args.runner, model=args.model, benchmark=args.benchmark,
               agent_revision=args.agent_revision, prompt_sha256=digest(args.prompt.read_bytes()), report=report)
    if not all(isinstance(v, str) and v.strip() for v in new.values()):
        raise ValueError("empty registration field")
    # Serialize concurrent read/modify/replace operations across processes.
    with closing(sqlite3.connect(path.with_name(path.name + ".lock"), timeout=30)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        roster = json_object(path.read_bytes()) if path.exists() else {"attempts": []}
        existing = lookup(roster, ident)
        if existing is not None:
            if all(existing.get(k) == v for k, v in new.items()):
                return existing
            raise ValueError(f"conflicting registration for {ident}")
        target = (path.parent / report).resolve()
        if target == path or target.exists() or any(
            (path.parent / e["report"]).resolve() == target for e in roster["attempts"] if "report" in e
        ):
            raise ValueError("choose a new, distinct score report path")
        new["registered_at"] = datetime.now(timezone.utc).isoformat()
        roster["attempts"].append(new)
        write_json(path, roster, replace=True)
    return new


def metadata(item):
    return {k: item[k] for k in ("runner", "model", "agent_revision", "prompt_sha256", "registered_at")
            if k in item}


def turn_claim(record):
    if record.get("scope") != "selected_turns":
        return None
    ids = record.get("turn_ids")
    if (not isinstance(ids, list) or not ids or not all(isinstance(t, str) and t for t in ids)
            or len(set(ids)) != len(ids) or not record.get("runner") or not record.get("session_id")):
        raise ValueError("invalid selected-turn provenance")
    return dict(runner=record["runner"].casefold(), session_id=record["session_id"], turn_ids=sorted(ids))


def check_claims(claims):
    used = {}
    for ident, claim in claims:
        if claim:
            for turn in claim["turn_ids"]:
                key = (claim["runner"], claim["session_id"], turn)
                owner = used.setdefault(key, ident)
                if owner != ident:
                    raise ValueError(f"turn {turn} already belongs to cohort attempt {owner}")


def record_claim(path, ident, record, report=None):
    """Serialize turn reservations and saved scores with roster registration."""
    claim = turn_claim(record)
    with closing(sqlite3.connect(path.with_name(path.name + ".lock"), timeout=30)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        roster = json_object(path.read_bytes())
        item = lookup(roster, ident)
        if item is None:
            raise ValueError(f"unknown cohort attempt {ident}")
        if item.get("turn_claim") and claim != item["turn_claim"]:
            raise ValueError("capture differs from registered turn binding")
        if claim and claim["runner"] != item["runner"].casefold():
            raise ValueError("bound runner differs from registered runner")
        claims = [(ident, claim)]
        for other in roster["attempts"]:
            previous = other.get("turn_claim")
            if claim and not previous and other.get("report"):
                saved = path.parent / other["report"]
                if saved.is_file():
                    source = json_object(saved.read_bytes()).get("sources", {}).get("runner_record", {})
                    previous = turn_claim(source)
            if previous and other["id"] == ident and previous != claim:
                raise ValueError("capture differs from existing cohort evidence")
            claims.append((other["id"], previous))
        check_claims(claims)
        if claim and "turn_claim" not in item:
            item["turn_claim"] = claim
            write_json(path,roster,replace=True)
        if report is not None:
            write_json(path.parent/item["report"],report)
