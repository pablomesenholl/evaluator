"""Build, verify or restore the lossless public benchmark archives (standard library)."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "benchmark-runs"
sys.path.insert(0, str(ROOT))


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load(path):
    return json.loads(path.read_text())


def native_export(attempt, runner, session, destination):
    """Copy one rollout or only the two selected-session MiniMax evidence tables."""
    from evaluator import capture
    if runner == "codex":
        paths = list((attempt / "home/.codex").glob(f"**/rollout-*-{session}.jsonl"))
        if len(paths) != 1:
            raise ValueError(f"{attempt.name}: expected exactly one native rollout")
        target = destination / "codex.jsonl"
        shutil.copyfile(paths[0], target)
        measured = capture.codex(target, session)
    else:
        source = attempt / "home/.minimax/v2/sqlite/runtime-state.sqlite"
        target = destination / "minimax.sqlite"
        with sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True) as db:
            db.execute("BEGIN")
            with sqlite3.connect(target) as output:
                for table in ("local_runtime_message_rows", "local_runtime_token_usage"):
                    schema = db.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
                    output.execute(schema)
                    cursor = db.execute(f'SELECT * FROM "{table}" WHERE session_id=? ORDER BY id', (session,))
                    placeholders = ",".join("?" for _ in cursor.description)
                    output.executemany(f'INSERT INTO "{table}" VALUES ({placeholders})', cursor)
        measured = capture.minimax(target, session)
    saved = load(attempt / "usage.json")
    for field in ("input_tokens", "output_tokens", "cached_tokens", "cache_write_tokens", "reasoning_tokens",
                  "total_tokens", "model_responses", "tool_calls", "wall_seconds"):
        if saved.get(field) is not None and measured.get(field) != saved[field]:
            raise ValueError(f"{attempt.name}: native export differs from saved telemetry: {field}")
    return target


def secret_values():
    """Read authentication values in memory for leak detection; never publish them."""
    values = set()
    def visit(value, key=""):
        if isinstance(value, dict):
            for name, child in value.items():
                visit(child, name)
        elif isinstance(value, list):
            for child in value:
                visit(child, key)
        elif isinstance(value, str) and len(value) >= 24 and re.search(r"token|secret|password|api.?key", key, re.I):
            values.add(value.encode())
    for home in [Path.home(), *DATA.glob("*/benchmark-runs/*/home")]:
        for pattern in (".codex/auth.json", ".magnus/config.json", ".minimax/auth/**/auth.json"):
            for path in home.glob(pattern):
                if path.stat().st_size:
                    visit(load(path))
    return values


def check_secrets(path, secrets):
    suspicious = re.compile(rb"(?:github_pat_[A-Za-z0-9_]{30,}|gh[pousr]_[A-Za-z0-9]{25,}|sk-proj-[A-Za-z0-9_-]{30,}|eyJ[A-Za-z0-9_-]{12,}\.eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{15,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)")
    overlap = max([512, *(len(value) for value in secrets)])
    tail = b""
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4*1024*1024), b""):
            data = tail + block
            if suspicious.search(data) or any(value in data for value in secrets):
                raise ValueError(f"Potential credential in publication input: {path}; value withheld")
            tail = data[-overlap:]


def build():
    """Keep originals local. Archive source/output plus a session-only native export."""
    secrets = secret_values()
    manifest = {"format": "benchmark-archives-v1", "selection": "40 registered scored capability attempts",
                "excluded": ["runner home/authentication/configuration", "caches", "source/.venv runtime symlink"],
                "attempts": []}
    for cohort in sorted(DATA.glob("*/cohort.json")):
        for entry in load(cohort)["attempts"]:
            score = load(cohort.parent / entry["report"])
            attempt = cohort.parent / "benchmark-runs" / entry["id"]
            record = {"cohort": cohort.parent.name, "attempt_id": entry["id"], "run_id": score["run"],
                      "runner": entry["runner"], "model": entry["model"], "files": [], "parts": []}
            with tempfile.TemporaryDirectory() as temporary:
                temporary = Path(temporary)
                native = native_export(attempt, entry["runner"].lower(), score["declared_run_provenance"]["session_id"], temporary)
                files = [(p, p.relative_to(attempt).as_posix()) for folder in ("source", "output")
                         for p in sorted((attempt / folder).rglob("*"))
                         if p.is_file() and not p.is_symlink() and "__pycache__" not in p.parts and p.name != ".DS_Store"]
                files.append((native, "telemetry/" + native.name))
                existing = sorted((cohort.parent / "archives").glob(f"{entry['id']}.tar.gz.part*"))
                if existing:
                    for path, name in files:
                        check_secrets(path, secrets)
                        record["files"].append({"path": name, "size": path.stat().st_size, "sha256": sha(path)})
                    record["parts"] = [{"path": path.relative_to(DATA).as_posix(), "size": path.stat().st_size,
                                        "sha256": sha(path)} for path in existing]
                    process(record, False)
                    manifest["attempts"].append(record)
                    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
                    continue
                archive = temporary / "run.tar.gz"
                with archive.open("wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0, compresslevel=1) as compressed:
                    with tarfile.open(fileobj=compressed, mode="w|") as tar:
                        for path, name in files:
                            check_secrets(path, secrets)
                            record["files"].append({"path": name, "size": path.stat().st_size, "sha256": sha(path)})
                            info = tar.gettarinfo(str(path), arcname=name)
                            info.uid = info.gid = info.mtime = 0
                            info.uname = info.gname = ""
                            with path.open("rb") as stream:
                                tar.addfile(info, stream)
                directory = cohort.parent / "archives"
                directory.mkdir(exist_ok=True)
                with archive.open("rb") as stream:
                    index = 0
                    while block := stream.read(49*1024*1024):
                        path = directory / f"{entry['id']}.tar.gz.part{index:03d}"
                        if path.exists():
                            raise FileExistsError(f"Archive already exists: {path}")
                        path.write_bytes(block)
                        record["parts"].append({"path": path.relative_to(DATA).as_posix(), "size": len(block), "sha256": sha(path)})
                        index += 1
            manifest["attempts"].append(record)
            (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
            print(f"Archived {entry['id']}: {len(record['files'])} files, {len(record['parts'])} parts", flush=True)
    if len(manifest["attempts"]) != 40:
        raise ValueError("Expected the reviewed 40-run publication sample")
    (DATA / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def safe_path(base, name):
    path = PurePosixPath(name)
    destination = base.joinpath(*path.parts)
    if path.is_absolute() or ".." in path.parts or not destination.resolve().is_relative_to(base.resolve()):
        raise ValueError(f"Unsafe archive path: {name}")
    return destination


def process(record, restore):
    base = DATA / record["cohort"] / "benchmark-runs" / record["attempt_id"]
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / "run.tar.gz"
        with archive.open("wb") as output:
            for part in record["parts"]:
                path = safe_path(DATA, part["path"])
                if path.stat().st_size != part["size"] or sha(path) != part["sha256"]:
                    raise ValueError(f"Corrupt archive part: {path}")
                with path.open("rb") as stream:
                    shutil.copyfileobj(stream, output)
        expected = {item["path"]: item for item in record["files"]}
        seen = set()
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                target = safe_path(base, member.name)
                if not member.isfile() or member.name not in expected or member.name in seen:
                    raise ValueError(f"Unexpected archive member: {member.name}")
                seen.add(member.name)
                info = expected[member.name]
                if member.size != info["size"]:
                    raise ValueError(f"Archive size mismatch: {member.name}")
                digest = hashlib.sha256()
                with tar.extractfile(member) as stream:
                    while block := stream.read(1024*1024):
                        digest.update(block)
                if digest.hexdigest() != info["sha256"]:
                    raise ValueError(f"Archive checksum mismatch: {member.name}")
                if restore:
                    if target.exists():
                        if sha(target) != info["sha256"]:
                            raise ValueError(f"Existing file differs; preserved: {target}")
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(member) as stream, target.open("xb") as output:
                        shutil.copyfileobj(stream, output)
                    target.chmod(member.mode & 0o777)
        if seen != set(expected):
            raise ValueError("Archive is missing declared files")
    print(("Restored " if restore else "Verified ") + record["attempt_id"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "restore", "build"))
    parser.add_argument("--id", action="append", help="Select an attempt; repeat as needed, otherwise all 40")
    args = parser.parse_args()
    try:
        if args.action == "build":
            if args.id:
                raise ValueError("Build always archives the complete publication sample")
            build()
            return
        records = load(DATA / "manifest.json")["attempts"]
        if args.id:
            missing = set(args.id) - {record["attempt_id"] for record in records}
            if missing:
                raise ValueError(f"Unknown attempt IDs: {sorted(missing)}")
            records = [record for record in records if record["attempt_id"] in args.id]
        for record in records:
            process(record, args.action == "restore")
    except (OSError, ValueError, KeyError, sqlite3.Error, tarfile.TarError) as exc:
        parser.exit(2, f"Archive operation failed: {exc}\n")


if __name__ == "__main__":
    main()
