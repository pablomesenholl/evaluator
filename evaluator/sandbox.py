"""Construct the WSL2 mount namespace. Mount destinations are launcher-owned."""

import os
from pathlib import Path
import re
import stat
import sysconfig


RUNTIMES = Path("/opt/evaluator-runtimes")
SYSTEM = [Path("/usr/bin"), Path("/usr/lib64"), Path("/usr/lib/git-core"),
          Path("/usr/lib") / (sysconfig.get_config_var("MULTIARCH") or "multiarch-unavailable"),
          Path("/usr/lib") / Path("/usr/bin/python3").resolve().name, Path("/usr/share/fonts"),
          Path("/usr/share/fontconfig"), Path("/usr/share/git-core"),
          Path("/usr/share/zoneinfo"), Path("/etc/fonts")]
CERT = "/etc/ssl/certs/ca-certificates.crt"


def physical(path):
    if path.resolve(strict=True) != path:
        raise ValueError(f"expected a physical absolute path without symlinks: {path}")
    return path


def arguments(attempt, config, runner, protected):
    """Only trusted OS paths, a dedicated runtime and selected auth files enter."""
    name = config.get("runtime", "default")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise ValueError("runtime must name one bundle under /opt/evaluator-runtimes")
    runtime = physical(RUNTIMES / name)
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

    if any(p == RUNTIMES or p.is_relative_to(runtime) for p in mountpoints):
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
    for rel in credentials:
        allowed = (rel == ".magnus/config.json" or
                   (runner == "codex" and rel == ".codex/auth.json") or
                   (runner == "minimax" and re.fullmatch(
                       r"\.minimax/auth/prod/(cn|en)/mcode-public/auth(-state)?\.json", rel)))
        if not allowed:
            raise ValueError(f"unsupported credential file {rel!r}")
        path = Path.home() / rel
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError(f"expected a regular, single-link credential file at {path}")
        readonly(path, "/home/runner/" + rel)
    env = {"HOME": "/home/runner", "CODEX_HOME": "/home/runner/.codex", "LANG": "C.UTF-8",
           "PATH": f"{runtime}/bin:{runtime}/venv/bin:/usr/bin:/bin",
           "SSL_CERT_FILE": CERT, "GIT_SSL_CAINFO": CERT, "USER": "runner",
           "PYTHONPATH": "/agent/src", "VIRTUAL_ENV": str(runtime / "venv")}
    for key, value in env.items():
        args += ["--setenv", key, value]
    return args + ["--chdir", "/agent", "--remount-ro", "/", "--"]


# Executed by the distro Python inside the namespace, before any runner starts.
# The private status descriptor is closed in the model subprocess by Popen.
PROBE = """
import os, shutil, subprocess, sys, tempfile
from pathlib import Path
fd, mode, delivery, network, *command = sys.argv[1:]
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
    subprocess.run(['.venv/bin/python', '-c', 'import magnus, postprocess, numpy, scipy, pandas, h5py, matplotlib'],
                   check=True)
    subprocess.run(['magnus', '--help'], check=True, stdout=subprocess.DEVNULL)
    if network == 'online':
        for check in (['git', 'ls-remote', '--exit-code', 'https://github.com/git/git', 'HEAD'],
                      ['magnus', 'list']):
            subprocess.run(check, check=True, timeout=60, stdout=subprocess.DEVNULL)
    if mode == 'preflight':
        print('preflight_ok', file=status)
    else:
        prompt = open('input-prompt.md', 'rb') if delivery == 'stdin' else subprocess.DEVNULL
        if delivery == 'argument':
            command[command.index('{prompt}')] = os.fsdecode(Path('input-prompt.md').read_bytes())
        child = subprocess.Popen(command, stdin=prompt)
        print('runner_started', file=status)
        code = child.wait()
        print(code, file=status)
        sys.exit(code if code >= 0 else 128-code)
"""
