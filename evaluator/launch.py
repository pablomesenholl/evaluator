"""Launch one registered attempt, preserving its inputs and process evidence."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import selectors
import shlex
import sys
import signal
import subprocess
import tempfile
import time

from . import register, sandbox
from .artifacts import digest, json_object


FILES = ("AGENTS.md", "pyproject.toml", "uv.lock", ".python-version",
         "scripts/run_opalx_simulation.py", "scripts/run_opalx_validation.py",
         "scripts/setup_latex.py", "scripts/compile_report.py", "scripts/inspect_report.py",
         "scripts/latex-toolchain.json", "src/blueprints/opalx-simulation.yaml",
         "src/blueprints/opalx-validation.yaml", "src/skills", "src/postprocess")


def snapshot(repo, revision, target):
    def git(*argv):
        result = subprocess.run(["git", "--no-replace-objects", "-C", repo, *argv],
                                capture_output=True, env={"PATH": os.defpath, "GIT_CONFIG_NOSYSTEM": "1",
                                                         "GIT_CONFIG_GLOBAL": "/dev/null"})
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace").strip())
        return result.stdout

    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision):
        raise ValueError("register the full Git commit hash")
    if git("rev-parse", "--verify", revision + "^{commit}").decode().strip() != revision:
        raise ValueError("registered revision must identify an available commit")
    tree = git("ls-tree", "-rz", revision, "--", *FILES)
    for record in tree.rstrip(b"\0").split(b"\0"):
        if not record:
            continue
        meta, name = record.split(b"\t", 1)
        mode, kind, oid = meta.split()
        path = Path(os.fsdecode(name))
        if (mode not in (b"100644", b"100755") or kind != b"blob" or path.is_absolute()
                or ".." in path.parts):
            raise ValueError(f"unsupported snapshot entry {path}")
        dest = target / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(git("cat-file", "blob", oid))
        dest.chmod(0o755 if mode == b"100755" else 0o644)
    if not (target / "AGENTS.md").is_file():
        raise ValueError("registered revision lacks AGENTS.md")


def command(config, args, item):
    runner = item["runner"].casefold()
    argv = args.argv if args.argv is not None else config.get("command")
    if argv is None and runner == "codex":
        argv = ["codex", "exec", "--json", "--skip-git-repo-check", "--sandbox", "workspace-write",
                "-c", "sandbox_workspace_write.network_access=true", "--model", "{model}", "-"]
    if not isinstance(argv, list) or not argv or not all(isinstance(v, str) and v for v in argv):
        raise ValueError("supply a nonempty runner argument vector with --exec or config.command")
    delivery = config.get("prompt_delivery", "stdin")
    if delivery not in ("stdin", "file", "argument") or argv.count("{prompt}") != int(delivery != "stdin"):
        raise ValueError("use stdin, or file/argument delivery with exactly one {prompt}")
    subs = {"{model}": item["model"], "{prompt}": "/agent/input-prompt.md" if delivery == "file" else "{prompt}"}
    argv = [subs.get(v, v) for v in argv]
    executable = Path(argv[0]).name
    known = {"codex": "codex", "mcode": "minimax"}
    if executable in known:
        if known[executable] != runner:
            raise ValueError("runner executable differs from registration")
        for i, arg in enumerate(argv):
            flag, _, value = arg.partition("=")
            if flag in ("resume", "fork", "--session", "--continue", "--remote", "--last"):
                raise ValueError("launch requires a fresh local runner session")
            if flag in ("--model", "-m"):
                model = value or (argv[i + 1] if i + 1 < len(argv) else None)
                if model != item["model"]:
                    raise ValueError("runner model differs from registration")
    return argv, delivery


def execute(prefix, argv, delivery, attempt, preflight, check_network):
    mode = "preflight" if preflight else "run"
    with (attempt / "sandbox.status").open("xb") as status, (attempt / "stdout.log").open("xb") as out, (
            attempt / "stderr.log").open("xb") as err:
        read_fd, write_fd = os.pipe()
        with os.fdopen(read_fd, "rb") as reader, os.fdopen(write_fd, "wb") as writer:
            full = prefix + ["/usr/bin/python3", "-I", "-c", sandbox.PROBE, str(write_fd),
                             mode, delivery, "online" if check_network else "offline", *argv]
            with subprocess.Popen(full, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env={"PATH": os.defpath},
                                  pass_fds=(write_fd,)) as proc, selectors.DefaultSelector() as streams:
                writer.close()
                try:
                    for src, dst in ((proc.stdout, out), (proc.stderr, err), (reader, status)):
                        streams.register(src, selectors.EVENT_READ, dst)
                    while streams.get_map():
                        for key, _ in streams.select():
                            chunk = os.read(key.fd, 65536)
                            if chunk:
                                key.data.write(chunk)
                            else:
                                streams.unregister(key.fd)
                    return proc.wait()
                finally:
                    if proc.poll() is None:
                        proc.kill()


def session_id(attempt, runner):
    with (attempt / "stdout.log").open("rb") as stream:
        for line in stream:
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(event, dict):
                continue
            if runner == "codex" and event.get("type") == "thread.started":
                return event.get("thread_id")
            if runner == "minimax":
                ident = event.get("session_id") or event.get("sessionId")
                if isinstance(ident, str) and ident:
                    return ident


def launch_command(args, config, preflight=False):
    argv = ["python3", "-m", "evaluator", "launch", str(args.cohort), "--id", args.id,
            "--agent", str(args.agent), "--prompt", str(args.prompt)]
    if config:
        argv += ["--config", str(config)]
    if preflight:
        argv += ["--preflight", "--check-network"]
    elif args.check_network:
        argv.append("--check-network")
    if getattr(args, "argv", None):
        argv += ["--exec", *args.argv]
    return shlex.join(argv)


def inputs(args):
    cohort = args.cohort.resolve(strict=True)
    item = register.entry(cohort, args.id)
    if Path(args.id).name != args.id or args.id in ("", ".", ".."):
        raise ValueError("invalid attempt ID")
    if not all(isinstance(item.get(k), str) and item[k].strip() for k in
               ("runner", "model", "benchmark", "agent_revision", "prompt_sha256", "report")):
        raise ValueError("incomplete registration")
    if item.get("failure_reason") or item.get("turn_claim") or (cohort.parent / item["report"]).exists():
        raise ValueError("attempt already has recorded evidence")
    runner = item["runner"].casefold()
    if runner not in ("codex", "minimax"):
        raise ValueError("registered runner must be Codex or MiniMax")
    if args.prompt.resolve(strict=True).is_relative_to(Path(__file__).resolve().parent / "references"):
        raise ValueError("cannot use evaluator reference data as a prompt")
    prompt = args.prompt.read_bytes()
    if digest(prompt) != item["prompt_sha256"]:
        raise ValueError("prompt SHA-256 differs from registration")
    return cohort, item, runner, prompt


def launch(args):
    cohort, item, runner, prompt = inputs(args)
    root = cohort.parent / "benchmark-runs"
    root.mkdir(mode=0o700, exist_ok=True)
    sandbox.physical(root)
    if args.preflight:
        attempt = Path(tempfile.mkdtemp(prefix=".preflight-", dir=root))
    else:
        attempt = root / args.id
        attempt.mkdir(mode=0o700)
    print(attempt, flush=True)
    start = time.monotonic()
    record = dict(item, started_at=datetime.now(timezone.utc).isoformat(), preflight=args.preflight,
                  check_network=args.check_network,
                  termination="launching", runner_exit_code=None, sandbox_exit_code=None)
    evidence = attempt / "launch.json"
    register.write_json(evidence, record)

    def interrupt(signum, frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        config = json_object(args.config.read_bytes()) if args.config else {}
        if set(config) - {"command", "prompt_delivery", "runtime", "credentials"}:
            raise ValueError("unknown launch configuration field")
        argv, delivery = command(config, args, item)
        record.update(command=argv, prompt_delivery=delivery, config=config)
        for name in ("home", "output", "source"):
            (attempt / name).mkdir(mode=0o700)
        if runner == "codex":
            (attempt / "home/.codex").mkdir(mode=0o700)
        source = attempt / "source"
        repo = args.agent.resolve(strict=True)
        snapshot(repo, item["agent_revision"], source)
        (source / "input-prompt.md").write_bytes(prompt)
        (source / "output").mkdir()
        (source / ".tools").mkdir()
        runtime = sandbox.runtime_path(config)
        manifest = runtime / "prepared.json"
        record["runtime"] = str(runtime)
        if manifest.exists():
            prepared = json_object(sandbox.physical(manifest).read_bytes())
            if (prepared["agent_revision"] != item["agent_revision"] or prepared["runner"] != runner or
                    prepared["lock_sha256"] != digest((source / "uv.lock").read_bytes())):
                raise ValueError("prepared runtime conflicts with registration or lockfile; run prepare")
            record["prepared"] = prepared
        elif runtime.name.startswith("prepared-"):
            raise ValueError("runtime preparation incomplete; rerun prepare")
        prefix = sandbox.arguments(attempt, config, runner,
                                   (repo, cohort, root, Path(__file__).resolve().parent), runtime)
        (source / ".venv").symlink_to(runtime / "venv")
        register.write_json(attempt / "sandbox.json", dict(bubblewrap=prefix, probe=sandbox.PROBE))
        register.write_json(evidence, record, replace=True)
        code = execute(prefix, argv, delivery, attempt, args.preflight, args.check_network)
        record["sandbox_exit_code"] = code
        status = (attempt / "sandbox.status").read_text().splitlines()
        if status == ["preflight_ok"] and code == 0:
            record["termination"] = "preflight_ok"
            print(f"Preflight passed. Evidence in {attempt}")
            print(launch_command(args, args.config))
        elif status[:1] == ["runner_started"]:
            record["termination"] = "runner_failed"
            if len(status) == 2:
                record["runner_exit_code"] = int(status[1])
                if code == 0 and status[1] == "0":
                    record["termination"] = "runner_exited"
        else:
            with (attempt / "stderr.log").open("rb") as log:
                log.seek(max(0, log.seek(0, 2) - 1500))
                print(log.read().decode(errors="replace"), file=sys.stderr)
            raise ValueError(f"sandbox or executable setup failed (exit {code}), see {attempt}/stderr.log")
        return 0 if record["termination"] in ("runner_exited", "preflight_ok") else 1
    except KeyboardInterrupt:
        record["termination"] = "interrupted"
        return 130
    except (OSError, ValueError, TypeError) as exc:
        record.update(termination="infrastructure_failure", error=str(exc))
        raise
    finally:
        if (attempt / "stdout.log").is_file():
            record["session_id"] = session_id(attempt, runner)
        signal.signal(signal.SIGTERM, previous)
        record.update(ended_at=datetime.now(timezone.utc).isoformat(), launcher_wall_seconds=time.monotonic()-start)
        register.write_json(evidence, record, replace=True)
