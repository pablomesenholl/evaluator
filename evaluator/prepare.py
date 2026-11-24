"""Prepare a revision-specific user runtime for a registered benchmark."""
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from . import launch, register, sandbox
from .artifacts import digest, json_object


def executable(name):
    path = shutil.which(name)
    if not path:
        raise ValueError(f"install {name} and add it to PATH before running prepare")
    return Path(path).resolve(strict=True)


def distribution(runner):
    if runner == "codex":
        binary = executable("codex")
        files = {f"bin/{name}": binary.with_name(name) for name in
                 ("codex", "codex-exec-server", "codex-code-mode-host")}
        version = subprocess.check_output([binary, "--version"], text=True).strip()
    else:
        root = executable("mcode").parent.parent
        release = (root / "current").read_text().strip()
        if not re.fullmatch(r"[\w.-]+", release) or release in (".", ".."):
            raise ValueError(f"invalid MiniMax release under {root}")
        release_dir = root / "releases" / release
        launcher = release_dir / ".mcode-launcher"
        node = re.search(r"^node='(/[^'\n]+)'$", launcher.read_text(), re.MULTILINE)
        if not node or not os.access(node[1], os.X_OK):
            raise ValueError(f"cannot locate the installed Node runtime specified by {launcher}")
        package = release_dir / "lib/node_modules/@minimax-ai/code"
        version = json_object((package / "package.json").read_bytes())["version"]
        if not (package / "cli.js").is_file() or not (package / "node_modules").is_dir():
            raise ValueError(f"incomplete MiniMax distribution at {package}")
        files = {"bin/node": Path(node[1]).resolve(strict=True), "lib/mcode": package}
    for path in files.values():
        if not path.exists():
            raise ValueError(f"incomplete {runner} installation: missing {path}")
    return version, files


def configuration(runner, name):
    config = {"runtime": name, "credentials": [".magnus/config.json"]}
    if runner == "codex":
        config["credentials"].append(".codex/auth.json")
    else:
        configs = sorted(Path.home().glob(".minimax/auth/prod/*/mcode-public/auth.json"))
        if len(configs) != 1:
            raise ValueError("expected one MiniMax login under ~/.minimax/auth/prod; select a region explicitly in a manual config")
        auth = configs[0]
        for file in (auth, auth.with_name("auth-state.json")):
            if file.is_file():
                config["credentials"].append(str(file.relative_to(Path.home())))
        config.update(command=["mcode", "exec", "--output-format", "json", "--model", "{model}", "{prompt}"],
                      prompt_delivery="argument")
    return config


def install(runtime, project, files, offline):
    for dest, src in files.items():
        path = runtime / dest
        path.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            # Publish the complete package at once. An interrupted uv install can
            # retry without merging directories containing npm-generated symlinks.
            if not path.exists():
                with tempfile.TemporaryDirectory(dir=path.parent) as staging:
                    ready = Path(staging) / "package"
                    shutil.copytree(src, ready, symlinks=True)
                    ready.rename(path)
        else:
            shutil.copy2(src, path)
    if "lib/mcode" in files:
        shim = runtime / "bin/mcode"
        if not shim.is_symlink():
            shim.symlink_to("../lib/mcode/cli.js")
    env = dict(os.environ, UV_PROJECT_ENVIRONMENT=str(runtime / "venv"))
    argv = [executable("uv"), "sync", "--project", project, "--python", "/usr/bin/python3.12",
            "--locked", "--no-install-project", "--link-mode", "copy"]
    subprocess.run(argv + (["--offline"] if offline else []), check=True, env=env)
    subprocess.run([runtime / "venv/bin/python", "-I", "-c",
                    "import magnus, numpy, scipy, pandas, matplotlib, h5py, pypdfium2"], check=True)


def prepare(args):
    cohort, item, runner, _, _ = launch.inputs(args)
    with tempfile.TemporaryDirectory() as temporary:
        project = Path(temporary)
        launch.snapshot(args.agent.resolve(strict=True), item["agent_revision"], project)
        try:
            version, files = distribution(runner)
            manifest = dict(agent_revision=item["agent_revision"], runner=runner, runner_version=version,
                            python=subprocess.check_output(["/usr/bin/python3.12", "--version"], text=True).strip(),
                            lock_sha256=digest((project / "uv.lock").read_bytes()))
            name = "prepared-" + runner + "-" + digest(json.dumps(manifest, sort_keys=True).encode())[:16]
            config = configuration(runner, name)
            runtime = sandbox.USER_RUNTIMES / name
            runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
            sandbox.physical(runtime)
            with (runtime / ".lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                marker = runtime / "prepared.json"
                if marker.exists():
                    if json_object(marker.read_bytes()) != manifest:
                        raise ValueError(f"conflicting manifest at {marker}")
                else:
                    install(runtime, project, files, args.offline)
                    register.write_json(marker, manifest)
        except subprocess.CalledProcessError as exc:
            raise ValueError(f"preparation failed at {exc.cmd[0]}; fix the diagnostic above and rerun prepare") from exc
    path = cohort.parent / f"{args.id}.{name}.json"
    try:
        register.write_json(path, config)
    except FileExistsError:
        if json_object(path.read_bytes()) != config:
            raise ValueError(f"existing operator configuration preserved at {path}; review it before launch")
    print(f"Runtime ready at {runtime}. To check it inside Bubblewrap, run")
    print(launch.launch_command(args, path, preflight=True))
    return 0
