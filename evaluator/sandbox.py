"""Construct the WSL2 mount namespace. Mount destinations are launcher-owned."""

import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sysconfig
import time


RUNTIMES = Path("/opt/evaluator-runtimes")
USER_RUNTIMES = Path.home() / ".local/share/evaluator/runtimes"
SYSTEM = [Path("/usr/bin"), Path("/usr/lib64"), Path("/usr/lib/git-core"),
          Path("/usr/lib") / (sysconfig.get_config_var("MULTIARCH") or "multiarch-unavailable"),
          Path("/usr/lib") / Path("/usr/bin/python3").resolve().name, Path("/usr/share/fonts"),
          Path("/usr/share/fontconfig"), Path("/usr/share/git-core"),
          Path("/usr/share/zoneinfo"), Path("/etc/fonts")]
CERT = "/etc/ssl/certs/ca-certificates.crt"
MINIMAX_MIN_LOGIN_SECONDS = 4 * 60 * 60
MINIMAX_AUTH = re.compile(r"\.minimax/auth/prod/(cn|en)/mcode-public/(auth(?:-state)?\.json)")


def physical(path):
    if path.resolve(strict=True) != path:
        raise ValueError(f"expected a physical absolute path without symlinks: {path}")
    return path


def runtime_path(config):
    name = config.get("runtime", "default")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("runtime must name one bundle using letters, digits, hyphens or underscores")
    local = USER_RUNTIMES
    runtime = local / name
    if not (runtime.exists() or runtime.is_symlink()):
        runtime = RUNTIMES / name
    if not (runtime.exists() or runtime.is_symlink()):
        raise ValueError(f"missing runtime {name!r} under {local} or {RUNTIMES}")
    return physical(runtime)


def check_minimax_login(data_dir, region):
    auth_dir = data_dir / "auth" / "prod" / region / "mcode-public"
    # MCode file-backed OAuth keys the account by the absolute auth root.
    account = hashlib.sha256(f"{data_dir / 'auth'}\0mcode-public".encode()).digest()
    account = base64.urlsafe_b64encode(account).decode().rstrip("=")
    key = f"com.minimax.mcode.oauth.prod.{region}\0{account}"
    login_region = "global" if region == "en" else "cn"
    valid = False
    try:
        credentials = json.loads((auth_dir / "auth.json").read_bytes())
        record = credentials["records"][key]
        state = json.loads((auth_dir / "auth-state.json").read_bytes())
        valid = (state["status"] == "authenticated" and state["region"] == region and
                state["generation"] == record["generation"] and
                type(record["expiresAtMs"]) is int and
                isinstance(record["accessToken"], str) and bool(record["accessToken"]))
    except (KeyError, TypeError, ValueError):
        pass
    if valid:
        remaining = record["expiresAtMs"] / 1000 - time.time()
        if remaining >= MINIMAX_MIN_LOGIN_SECONDS:
            return
        expiry = datetime.fromtimestamp(record["expiresAtMs"] / 1000, timezone.utc).isoformat()
        raise ValueError(
            f"MiniMax access token expires at {expiry} ({remaining / 3600:.2f} hours remaining); "
            "at least 4 hours are required before preflight or launch. "
            f"On the host run mcode login --region {login_region}. If expiry is unchanged, "
            f"run mcode logout, then mcode login --region {login_region}, and preflight again.")
    raise ValueError(f"MiniMax login unavailable or expiring. On the host run mcode login --region {login_region}, then preflight.")


def arguments(attempt, config, runner, protected, runtime):
    """Only trusted OS paths, a dedicated runtime and selected auth files enter."""
    if not runtime.is_dir():
        raise ValueError(f"missing runtime directory: {runtime}")
    args = ["/usr/bin/bwrap", "--unshare-all", "--share-net", "--die-with-parent",
            "--new-session", "--cap-drop", "ALL", "--clearenv"]
    mountpoints = [Path(line.split()[4].replace(r"\040", " "))
                   for line in Path("/proc/self/mountinfo").read_text().splitlines()]

    def readonly(path, dest=None):
        physical(path)
        if not (path.is_dir() or path.is_file()):
            raise ValueError(f"unexpected mount type: {path}")
        if any(p != path and p.is_relative_to(path) for p in mountpoints):
            raise ValueError(f"unexpected nested mount under {path}")
        if any(p.is_relative_to(path) or path.is_relative_to(p) for p in protected):
            raise ValueError(f"mount overlaps protected data: {path}")
        args.extend(["--ro-bind", str(path), str(dest or path)])

    if any(p == runtime.parent or p.is_relative_to(runtime) for p in mountpoints):
        raise ValueError(f"unexpected mount in runtime bundle {runtime}")
    for path in SYSTEM:
        if path.exists():
            readonly(path)
    for alias in ("bin", "lib", "lib64"):
        args.extend(["--symlink", f"usr/{alias}", f"/{alias}"])
    for path in ("/etc/hosts", "/etc/nsswitch.conf", CERT):
        readonly(Path(path))
    dns = Path("/etc/resolv.conf").resolve(strict=True)
    if str(dns) not in ("/etc/resolv.conf", "/mnt/wsl/resolv.conf",
                        "/run/systemd/resolve/stub-resolv.conf", "/run/systemd/resolve/resolv.conf",
                        "/run/resolvconf/resolv.conf"):
        raise ValueError(f"unexpected DNS configuration target {dns}")
    readonly(dns, "/etc/resolv.conf")
    # Some native clients use getpwuid() even when HOME is set.
    identity = {"passwd": f"runner:x:{os.getuid()}:{os.getgid()}::/home/runner:/bin/sh",
                "group": f"runner:x:{os.getgid()}:"}
    for name, line in identity.items():
        path = attempt / name
        path.write_text(line + "\n")
        args += ["--ro-bind", str(path), "/etc/" + name]
    # All nested mountpoints in source and HOME were created by this launcher.
    args += ["--proc", "/proc", "--remount-ro", "/proc", "--dev", "/dev",
             "--tmpfs", "/tmp", "--ro-bind", str(physical(attempt / "source")), "/agent",
             "--bind", str(physical(attempt / "output")), "/agent/output",
             "--tmpfs", "/agent/.tools", "--bind", str(physical(attempt / "home")), "/home/runner"]
    # Only installation directories may enter. A read-only bind of a socket
    # still allows connect(), so reject sockets and other special entries.
    bundles = [runtime / "bin", runtime / "venv"]
    if (runtime / "lib").exists():
        bundles.append(runtime / "lib")
    for bundle in bundles:
        readonly(bundle)
        if not bundle.is_dir():
            raise ValueError(f"expected a runtime directory: {bundle}")
        for path in bundle.rglob("*"):
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode):
                target = path.resolve(strict=True)
                if not any(target.is_relative_to(parent) for parent in (*bundles, *SYSTEM)):
                    raise ValueError(f"runtime link points outside approved installation: {path}")
            elif not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError(f"special file in runtime: {path}")
    defaults = [".magnus/config.json"]
    if runner == "codex":
        defaults.append(".codex/auth.json")
    credentials = config.get("credentials", defaults)
    if not isinstance(credentials, list):
        raise ValueError("credentials must be a list of HOME-relative filenames")
    minimax_files = set()
    minimax_data = Path.home() / ".minimax"
    for rel in credentials:
        match = MINIMAX_AUTH.fullmatch(rel) if runner == "minimax" and isinstance(rel, str) else None
        allowed = rel == ".magnus/config.json" or (runner == "codex" and rel == ".codex/auth.json") or match
        if not allowed:
            raise ValueError(f"unsupported credential file {rel!r}")
        path = Path.home() / rel
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"expected a regular, single-link credential file at {path}")
        if match:
            minimax_files.add(match.groups())
        else:
            readonly(path, "/home/runner/" + rel)
    env = {"HOME": "/home/runner", "CODEX_HOME": "/home/runner/.codex", "LANG": "C.UTF-8",
           "PATH": f"{runtime}/bin:{runtime}/venv/bin:/usr/bin:/bin",
           "SSL_CERT_FILE": CERT, "GIT_SSL_CAINFO": CERT, "USER": "runner",
           "PYTHONPATH": "/agent/src", "VIRTUAL_ENV": str(runtime / "venv")}
    if "minimax_first_event_timeout_ms" in config:
        timeout = config["minimax_first_event_timeout_ms"]
        if runner != "minimax" or type(timeout) is not int or not 1 <= timeout <= 3_600_000:
            raise ValueError("minimax_first_event_timeout_ms requires MiniMax and an integer from 1 to 3600000")
        env["MCODE_LLM_FIRST_EVENT_TIMEOUT_MS"] = str(timeout)
    if minimax_files:
        region = min(minimax_files)[0]
        if minimax_files != {(region, "auth.json"), (region, "auth-state.json")}:
            raise ValueError("select both MiniMax auth files from exactly one login region")
        state = attempt / "home/.minimax"
        state.mkdir(mode=0o700)
        # Preserve the path used by OAuth while exposing only this attempt's data.
        args += ["--bind", str(state), str(minimax_data)]
        for _, name in sorted(minimax_files):
            path = minimax_data / "auth" / "prod" / region / "mcode-public" / name
            readonly(path)
        check_minimax_login(minimax_data, region)
        env["MINIMAX_DATA_DIR"] = str(minimax_data)
    for key, value in env.items():
        args += ["--setenv", key, value]
    return args + ["--chdir", "/agent", "--remount-ro", "/", "--"]


# Executed by the distro Python inside the namespace, before any runner starts.
# The private status descriptor is closed in the model subprocess by Popen.
PROBE = """
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
fd, mode, delivery, network, retry, retry_fd, *command = sys.argv[1:]
retry = json.loads(retry)
with os.fdopen(int(fd), 'w', buffering=1) as status:
    for path in ('/', '/agent', '/agent/input-prompt.md', os.environ['VIRTUAL_ENV']):
        if not os.statvfs(path).f_flag & os.ST_RDONLY:
            sys.exit(f'expected read-only mount: {path}')
    for path in ('output', '/home/runner', '/tmp', '.tools'):
        with tempfile.TemporaryFile(dir=path):
            pass
    for name in (command[0], 'magnus', '.venv/bin/python'):
        if not shutil.which(name):
            sys.exit(f'missing executable in sandbox: {name}')
    def check(label, argv, remedy):
        try:
            subprocess.run(argv, check=True, timeout=60, stdout=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as exc:
            sys.exit(f'{label} failed: {exc}. {remedy}')
        print(f'{label} passed', file=sys.stderr)

    check('Python dependencies', ['.venv/bin/python', '-c',
          'import magnus, postprocess, numpy, scipy, pandas, h5py, matplotlib, pypdfium2'],
          'Run prepare for this revision and inspect the import error above')
    check('Magnus CLI', ['magnus', '--help'], 'Verify the installed Magnus entry point')
    if mode == 'preflight':
        runner = Path(command[0]).name
        if runner in ('codex', 'mcode'):
            check('Runner startup', [command[0], 'exec', '--help'], 'Check the staged runner installation')
        else:
            print('Custom runner: checked executable lookup only', file=sys.stderr)
        if runner == 'codex' and '--sandbox' in command and 'workspace-write' in command:
            check('Codex workspace-write sandbox', [command[0], 'sandbox', '-c',
                  'sandbox_mode="workspace-write"', '-c', 'sandbox_workspace_write.network_access=true',
                  '--', '/bin/true'], 'Inspect the nested sandbox diagnostic before choosing a policy')
        if retry:
            check('MiniMax retry transport', ['node', '--import', '/evaluator-minimax-retry.mjs',
                  '-e', 'if (typeof fetch !== "function") process.exit(1)'],
                  'Verify the prepared Node runtime and retry helper')
    if network == 'online':
        check('GitHub', ['git', 'ls-remote', '--exit-code', 'https://github.com/git/git', 'HEAD'],
              'Check DNS, certificates and internet connectivity')
        check('Magnus backend', ['magnus', 'list'], 'Verify the Magnus login and backend address')
    if mode == 'preflight':
        print('preflight_ok', file=status)
    else:
        prompt = open('input-prompt.md', 'rb') if delivery == 'stdin' else subprocess.DEVNULL
        if delivery == 'argument':
            command[command.index('{prompt}')] = os.fsdecode(Path('input-prompt.md').read_bytes())
        env = dict(os.environ)
        if retry:
            env.update(EVALUATOR_MINIMAX_RETRY=json.dumps(retry), EVALUATOR_RETRY_FD=retry_fd)
            command = ['node', '--import', '/evaluator-minimax-retry.mjs',
                       str(Path(shutil.which(command[0])).resolve()), *command[1:]]
        child = subprocess.Popen(command, stdin=prompt, env=env,
                                 pass_fds=(int(retry_fd),) if retry else ())
        print('runner_started', file=status)
        code = child.wait()
        print(code, file=status)
        sys.exit(code if code >= 0 else 128-code)
"""
