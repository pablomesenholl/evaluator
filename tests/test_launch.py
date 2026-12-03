import argparse
import base64
import contextlib
import io
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from evaluator import launch, prepare, register, sandbox
from evaluator.cli import main


class LaunchTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.repo = self.base / "checkout"
        self.repo.mkdir()
        self.git("init", "-q")
        for name in ("AGENTS.md", "src/skills/workflow/SKILL.md", "tests/answer", "benchmarks/key"):
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(name)
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "snapshot")
        self.revision = self.git("rev-parse", "HEAD").strip()
        (self.repo / "AGENTS.md").write_text("dirty")
        self.prompt = self.base / "prompt"
        self.prompt.write_bytes(b"physics\r\n")
        self.args = argparse.Namespace(id="one", cohort=self.base / "pilot.json", prompt=self.prompt,
            agent_revision=self.revision, benchmark="fodo-no-spacecharge-precise", runner="Codex",
            model="test", report=None, config=self.base / "config.json", argv=["true"],
            preflight=False, check_network=False, agent=self.repo)
        register.register(self.args)
        self.args.config.write_text(json.dumps({"credentials": []}))
        self.runtimes = self.base / "runtimes"
        venv = self.runtimes / "default/venv/bin"
        venv.mkdir(parents=True)
        (self.runtimes / "default/bin").mkdir()
        for exe, src in (("python", "/usr/bin/true"), ("magnus", "/usr/bin/true")):
            (venv / exe).symlink_to(src)
        local_patch = patch.object(sandbox, "USER_RUNTIMES", self.base / "user-runtimes")
        local_patch.start()
        self.addCleanup(local_patch.stop)
        runtime_patch = patch.object(sandbox, "RUNTIMES", self.runtimes)
        runtime_patch.start()
        self.addCleanup(runtime_patch.stop)
        self.attempt = self.base / "benchmark-runs/one"

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.repo, *args], text=True)

    def run_launch(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return launch.launch(self.args)

    def test_validation(self):
        self.args.id = "missing"
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.run_launch()
        self.args.id = "one"
        self.prompt.write_bytes(b"physics\n")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.run_launch()
        self.prompt.write_bytes(b"physics\r\n")
        roster = json.loads(self.args.cohort.read_bytes())
        roster["attempts"][0]["agent_revision"] = "0" * 40
        self.args.cohort.write_text(json.dumps(roster))
        with self.assertRaises(ValueError):
            self.run_launch()

    def test_no_fallback(self):
        self.args.preflight = True
        with patch.object(launch, "execute", side_effect=OSError("no namespaces")) as execute:
            with self.assertRaisesRegex(OSError, "no namespaces"):
                self.run_launch()
        execute.assert_called_once()
        prefix = execute.call_args.args[0]
        self.assertEqual(prefix[0], "/usr/bin/bwrap")
        evidence, = self.attempt.parent.glob(".preflight-*/launch.json")
        self.assertEqual(json.loads(evidence.read_text())["termination"], "infrastructure_failure")
        self.assertFalse(self.attempt.exists())

    def test_separate_attempts(self):
        def mock_run(prefix, argv, delivery, attempt, preflight, check_network):
            (attempt / "sandbox.status").write_text("runner_started\n7\n")
            (attempt / "stdout.log").write_text('{"type":"thread.started","thread_id":"example"}\n')
            (attempt / "output/run").mkdir()
            return 7
        with patch.object(launch, "execute", side_effect=mock_run):
            self.assertEqual(self.run_launch(), 1)
            with self.assertRaises(FileExistsError):
                self.run_launch()
            self.args.id = "two"
            register.register(self.args)
            self.assertEqual(self.run_launch(), 1)
        for attempt in (self.attempt, self.attempt.with_name("two")):
            record = json.loads((attempt / "launch.json").read_bytes())
            self.assertEqual((record["termination"], record["runner_exit_code"]), ("runner_failed", 7))
            self.assertEqual(record["session_id"], "example")
            self.assertEqual((attempt / "source/AGENTS.md").read_text(), "AGENTS.md")
            self.assertEqual((attempt / "source/input-prompt.md").read_bytes(), self.prompt.read_bytes())
            self.assertFalse((attempt / "source/benchmarks").exists())
            self.assertTrue((attempt / "output/run").is_dir())

    def test_snapshot_symlink(self):
        (self.repo / "src/skills/link").symlink_to(self.prompt)
        self.git("add", ".")
        self.git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "link")
        with self.assertRaisesRegex(ValueError, "unsupported snapshot"):
            launch.snapshot(self.repo, self.git("rev-parse", "HEAD").strip(), self.base / "snapshot")

    def test_minimax_login_checks_path_and_expiry(self):
        data = self.base / ".minimax"
        auth = data / "auth/prod/cn/mcode-public"
        auth.mkdir(parents=True)
        host_key = hashlib.sha256(f"{data / 'auth'}\0mcode-public".encode()).digest()
        account = base64.urlsafe_b64encode(host_key).decode().rstrip("=")
        key = f"com.minimax.mcode.oauth.prod.cn\0{account}"
        record = {"accessToken": "fixture", "generation": 1,
                  "expiresAtMs": int(time.time() * 1000) + 8 * 3600_000}
        (auth / "auth-state.json").write_text(json.dumps({"status": "authenticated", "region": "cn", "generation": 1}))
        credentials = auth / "auth.json"
        credentials.write_text(json.dumps({"records": {key: record}}))
        sandbox.check_minimax_login(data, "cn")
        credentials.write_text(json.dumps({"records": {"different-home": record}}))
        with self.assertRaisesRegex(ValueError, "mcode login --region cn"):
            sandbox.check_minimax_login(data, "cn")
        record["expiresAtMs"] = 0
        credentials.write_text(json.dumps({"records": {key: record}}))
        with self.assertRaisesRegex(ValueError, "mcode login --region cn"):
            sandbox.check_minimax_login(data, "cn")

    def test_minimax_login_requires_four_hours_including_authenticated_expired_token(self):
        data = self.base / ".minimax"
        auth = data / "auth/prod/cn/mcode-public"
        auth.mkdir(parents=True)
        account = base64.urlsafe_b64encode(hashlib.sha256(
            f"{data / 'auth'}\0mcode-public".encode()).digest()).decode().rstrip("=")
        key = f"com.minimax.mcode.oauth.prod.cn\0{account}"
        (auth / "auth-state.json").write_text(json.dumps(
            {"status": "authenticated", "region": "cn", "generation": 1}))
        now = 1_800_000_000
        for remaining in (-1, 30, 1800, 14_399, 14_400, 28_800):
            with self.subTest(remaining=remaining), patch.object(sandbox.time, "time", return_value=now):
                (auth / "auth.json").write_text(json.dumps({"records": {key: {
                    "accessToken": "fixture", "generation": 1,
                    "expiresAtMs": (now + remaining) * 1000}}}))
                if remaining < 14_400:
                    with self.assertRaisesRegex(ValueError, "expires at .*at least 4 hours") as error:
                        sandbox.check_minimax_login(data, "cn")
                    self.assertIn("mcode logout", str(error.exception))
                    self.assertNotIn("fixture", str(error.exception))
                else:
                    sandbox.check_minimax_login(data, "cn")

    @unittest.skipUnless(shutil.which("bwrap"), "Bubblewrap is required")
    def test_minimax_first_event_timeout_inside_sandbox(self):
        self.args.runner = "MiniMax"
        self.args.id = "mini-timeout"
        register.register(self.args)
        binary = self.runtimes / "default/bin/timeout-check"
        binary.write_text('#!/bin/sh\nexec /usr/bin/python3 -c \'import os; '
                          'assert os.environ["MCODE_LLM_FIRST_EVENT_TIMEOUT_MS"] == "1200000"; '
                          'print("timeout verified")\'\n')
        binary.chmod(0o755)
        self.args.argv = ["timeout-check"]
        self.args.config.write_text(json.dumps({"credentials": [],
                                               "minimax_first_event_timeout_ms": 1_200_000}))
        self.assertEqual(self.run_launch(), 0)
        attempt = self.attempt.with_name("mini-timeout")
        self.assertIn("timeout verified", (attempt / "stdout.log").read_text())
        record = json.loads((attempt / "launch.json").read_text())
        self.assertEqual(record["config"]["minimax_first_event_timeout_ms"], 1_200_000)

    def test_minimax_first_event_timeout_validation(self):
        for i, (runner, value) in enumerate([
                ("MiniMax", v) for v in (0, -1, True, "1200000", None, 1.5, 3_600_001)
        ] + [("Codex", 1_200_000)]):
            with self.subTest(runner=runner, value=value):
                self.args.runner = runner
                self.args.id = f"bad-timeout-{i}"
                register.register(self.args)
                self.args.config.write_text(json.dumps({"credentials": [],
                                                       "minimax_first_event_timeout_ms": value}))
                with patch.object(launch, "execute") as execute:
                    with self.assertRaisesRegex(ValueError, "minimax_first_event_timeout_ms"):
                        self.run_launch()
                    execute.assert_not_called()

    @unittest.skipUnless(shutil.which("bwrap") and shutil.which("node"), "Bubblewrap and Node.js are required")
    def test_minimax_request_retry_inside_sandbox(self):
        runtime = self.runtimes / "default"
        binary = runtime / "bin/node"
        shutil.copy2(shutil.which("node"), binary.with_name("node-real"))
        binary.write_text('#!/bin/sh\nexec "$0-real" --import "$(dirname "$0")/gateway.mjs" "$@"\n')
        binary.chmod(0o755)
        (runtime / "bin/gateway.mjs").write_text("""
let requests = 0;
globalThis.fetch = async (url, opts) => {
    if (opts.body !== JSON.stringify({model:'test', messages:['physics\\r\\n']})) throw Error('prompt changed');
    return new Response('result', {status: ++requests === 2 ? 502 : 200});
};
""")
        cli = runtime / "bin/mcode"
        cli.write_text("""
import {appendFileSync, readFileSync} from 'node:fs';
if (process.argv.includes('--help')) process.exit(0);
const prompt = process.argv.at(-1);
if (prompt !== readFileSync('/agent/input-prompt.md','utf8')) throw Error('prompt mismatch');
const options = {method:'POST', body:JSON.stringify({model:'test',messages:[prompt]})};
const url = 'https://agent.minimax.cn/mavis/api/v1/llm/v1/messages';
if ((await fetch(url, options)).status !== 200) process.exit(4);
appendFileSync('/agent/output/submissions', 'one mock simulation\\n');
if ((await fetch(url, options)).status !== 200) process.exit(4);
console.log(JSON.stringify({type:'exec.result', sessionId:'same-native-session',status:'succeeded'}));
""")
        cli.chmod(0o755)
        self.args.id = "mini-retry"
        self.args.runner = "MiniMax"
        register.register(self.args)
        self.args.argv = ["mcode", "exec", "--permission", "full", "--model", "test", "{prompt}"]
        self.args.config.write_text(json.dumps({"credentials": [], "prompt_delivery": "argument",
                                               "minimax_retry": {"max_retries": 1}}))
        self.assertEqual(self.run_launch(), 0)
        attempt = self.attempt.with_name("mini-retry")
        self.assertEqual((attempt / "output/submissions").read_text(), "one mock simulation\n")
        record = json.loads((attempt / "launch.json").read_bytes())
        self.assertEqual(record["termination"], "runner_exited")
        self.assertEqual(record["session_id"], "same-native-session")
        self.assertEqual(record["request_retries"], 1)
        self.assertGreaterEqual(record["retry_wait_seconds"], 5)
        self.assertGreaterEqual(record["launcher_wall_seconds"], record["retry_wait_seconds"])
        events = [json.loads(line) for line in (attempt / "retry-events.jsonl").read_text().splitlines()]
        self.assertEqual([e["status"] for e in events if e["type"] == "response"], [200, 200])

    @unittest.skipUnless(shutil.which("bwrap"), "Linux Bubblewrap is not installed")
    def test_dba_lattice_prompt_attachments(self):
        directory = self.repo / "benchmarks/dba-lattice"
        directory.mkdir()
        for name, data in (("cell.json", b'{"cells":6}\n'), ("theory.md", b"canonical coordinates\r\n")):
            (directory / name).write_bytes(data)
        self.git("add", "benchmarks/dba-lattice")
        self.git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "attachments")
        self.args.agent_revision = self.git("rev-parse", "HEAD").strip()
        self.args.id = "dba"
        self.args.benchmark = "dba-lattice"
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["register", str(self.args.cohort), "--id", self.args.id,
                                   "--runner", self.args.runner, "--model", self.args.model,
                                   "--agent-revision", self.args.agent_revision, "--benchmark", self.args.benchmark,
                                   "--agent", str(self.repo), "--prompt", str(self.prompt)]), 0)
        expected = {name: launch.digest((directory / name).read_bytes()) for name in ("cell.json", "theory.md")}
        (directory / "cell.json").write_text("uncommitted change")
        self.args.argv = ["/usr/bin/python3", "-c", r"""
import os, sys
from pathlib import Path
assert sys.stdin.buffer.read() == b'physics\r\n'
assert Path('cell.json').read_bytes() == b'{"cells":6}\n'
assert Path('theory.md').read_bytes() == b'canonical coordinates\r\n'
assert all(os.statvfs(p).f_flag & os.ST_RDONLY for p in ('cell.json', 'theory.md'))
assert not Path('benchmarks').exists()
"""]
        self.assertEqual(self.run_launch(), 0)
        attempt = self.attempt.with_name("dba")
        self.assertEqual(json.loads((attempt / "launch.json").read_bytes())["prompt_attachments_sha256"], expected)

        roster = json.loads(self.args.cohort.read_bytes())
        roster["attempts"][-1]["prompt_attachments_sha256"]["cell.json"] = "0" * 64
        self.args.cohort.write_text(json.dumps(roster))
        self.args.preflight = True
        with self.assertRaisesRegex(ValueError, "attachment SHA-256"):
            self.run_launch()

    @unittest.skipUnless(shutil.which("bwrap"), "Linux Bubblewrap is not installed")
    def test_bubblewrap_smoke(self):
        previous = self.attempt.with_name("older") / "output/secret"
        previous.parent.mkdir(parents=True)
        previous.touch()
        reference = Path(launch.__file__).resolve().parent / "references/fodo-precise.json"
        self.args.argv = ["/usr/bin/python3", "-c", """
import os, sys
from pathlib import Path
assert sys.stdin.buffer.read() == b'physics\\r\\n'
assert Path('AGENTS.md').read_text() == 'AGENTS.md'
assert Path('src/skills/workflow/SKILL.md').exists()
assert not any(Path(p).exists() for p in sys.argv[1:])
for path in ('/', '/agent', '/usr/bin', '/agent/input-prompt.md'):
    assert os.statvfs(path).f_flag & os.ST_RDONLY
for path in ('/agent/AGENTS.md', '/agent/input-prompt.md', '/outside'):
    try:
        with open(path, 'ab'):
            pass
    except PermissionError:
        pass
    except OSError as exc:
        assert exc.errno == 30, exc  # EROFS
    else:
        raise AssertionError(path)
p = Path('output/trial/simulations/mock')
p.mkdir(parents=True)
(p/'result').write_text('generated')
print('runner output')
print('runner error', file=sys.stderr)
sys.exit(9)
""", str(self.prompt), str(previous), str(reference), "/agent/tests", "/agent/benchmarks",
                          "/var/run/docker.sock", str(self.attempt / "launch.json")]
        self.assertEqual(self.run_launch(), 1)
        self.assertEqual((self.attempt / "stdout.log").read_text().strip(), "runner output")
        self.assertIn("runner error", (self.attempt / "stderr.log").read_text())
        self.assertEqual((self.attempt / "output/trial/simulations/mock/result").read_text(), "generated")
        self.assertEqual(json.loads((self.attempt / "launch.json").read_bytes())["runner_exit_code"], 9)

    def test_registration_conflict_and_runner_selection(self):
        obj = json.loads(self.args.cohort.read_bytes())
        obj["attempts"].append(obj["attempts"][0])
        self.args.cohort.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError, "duplicate attempt"):
            self.run_launch()
        for argv in (["codex", "exec", "--model", "wrong"], ["codex", "exec", "resume"],
                     ["mcode", "exec"]):
            self.args.argv = argv
            with self.assertRaises(ValueError):
                launch.command({}, self.args, obj["attempts"][0])

    def test_reject_unapproved_mounts(self):
        config = {"runtime": "../../secrets"}
        self.args.config.write_text(json.dumps(config))
        self.args.preflight = True
        with self.assertRaisesRegex(ValueError, "bundle"):
            self.run_launch()
        self.args.config.write_text(json.dumps({"credentials": [".git-credentials"]}))
        with self.assertRaisesRegex(ValueError, "unsupported credential"):
            self.run_launch()
        self.args.config.write_text(json.dumps({"credentials": []}))
        (self.runtimes / "default/bin/leak").symlink_to(self.prompt)
        with self.assertRaisesRegex(ValueError, "outside approved installation"):
            self.run_launch()

    @unittest.skipUnless(shutil.which("bwrap"), "Linux Bubblewrap is not installed")
    def test_real_preflight_and_minimax_delivery(self):
        self.args.id = "mini"
        self.args.runner = "MiniMax"
        register.register(self.args)
        self.args.config.write_text(json.dumps({"prompt_delivery": "argument", "credentials": []}))
        self.args.argv = ["missing-runner", "{prompt}"]
        self.args.preflight = True
        with self.assertRaisesRegex(ValueError, "sandbox or executable setup failed"):
            self.run_launch()
        self.args.argv = ["/usr/bin/python3", "-c",
                          "import sys; assert sys.argv[1] == 'physics\\r\\n'; "
                          "import json; print(json.dumps(dict(sessionId='mini-native')))", "{prompt}"]
        self.assertEqual(self.run_launch(), 0)
        self.args.preflight = False
        self.assertEqual(self.run_launch(), 0)
        record = json.loads((self.attempt.with_name("mini") / "launch.json").read_bytes())
        self.assertEqual(record["session_id"], "mini-native")
        self.assertEqual(record["runner_exit_code"], 0)

    def test_prepare_retry_reuse_and_conflict(self):
        (self.repo / "uv.lock").write_text("fixture")
        self.git("add", "uv.lock")
        self.git("-c", "user.name=Test", "-c", "user.email=t@example.org", "commit", "-qm", "lock")
        self.args.id = "prep"
        self.args.agent_revision = self.git("rev-parse", "HEAD").strip()
        self.args.offline = True
        register.register(self.args)
        with patch.object(prepare, "distribution", return_value=("1", {})), patch.object(
                prepare, "install", side_effect=[OSError("interrupted"), None]) as install:
            with self.assertRaisesRegex(OSError, "interrupted"):
                prepare.prepare(self.args)
            self.assertFalse(list(sandbox.USER_RUNTIMES.glob("*/prepared.json")))
            with contextlib.redirect_stdout(io.StringIO()):
                prepare.prepare(self.args)
                prepare.prepare(self.args)
            self.assertEqual(install.call_count, 2)
            manifest, = sandbox.USER_RUNTIMES.glob("*/prepared.json")
            data = json.loads(manifest.read_bytes())
            data["lock_sha256"] = "wrong"
            manifest.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "conflicting manifest"):
                prepare.prepare(self.args)

    def test_missing_codex_companion(self):
        binary = self.base / "codex"
        shutil.copy2("/usr/bin/true", binary)
        with patch.object(prepare, "executable", return_value=binary):
            with self.assertRaisesRegex(ValueError, "missing .*codex-exec-server"):
                prepare.distribution("codex")

    @unittest.skipUnless(shutil.which("bwrap"), "Linux Bubblewrap is not installed")
    def test_dependency_probe_blocks_missing_pdfium(self):
        fake = self.runtimes / "default/venv/bin/python"
        fake.unlink()
        fake.write_text("#!/bin/sh\ncase \"$2\" in *pypdfium2*) echo 'missing pypdfium2' >&2; exit 1;; esac\n")
        fake.chmod(0o755)
        self.args.preflight = True
        with self.assertRaisesRegex(ValueError, "sandbox or executable setup failed"):
            self.run_launch()
        log, = self.attempt.parent.glob(".preflight-*/stderr.log")
        self.assertIn("missing pypdfium2", log.read_text())

    @unittest.skipUnless(shutil.which("bwrap"), "Linux Bubblewrap is not installed")
    def test_registered_cli_scoring_rehearsal(self):
        run_id = self.args.benchmark + "-synthetic"
        mock = """
import json, shutil, sys
from pathlib import Path
run = Path('output') / sys.argv[1]
analysis = run / 'simulations/001/analysis/001-final'
(analysis / 'data').mkdir(parents=True)
(analysis / 'data/history.csv').write_text(
    's_m,num_particles,rms_x_mm,rms_y_mm,emit_x_mm_mrad,emit_y_mm_mrad\\n' +
    ''.join(f'{i/1000},10000,100,100,0.2,0.2\\n' for i in range(2001)))
(analysis / 'manifest.json').write_text(json.dumps(dict(run_id=run.name, simulation_id='001',
    status='completed', definition='OPALX-reported normalized RMS emittance and centered transverse RMS sizes',
    conversions={'emittance_m_to_mm_mrad':1e6}, data=['data/history.csv'])))
(run / 'prompt').mkdir()
shutil.copy('input-prompt.md', run / 'prompt/input-prompt.md')
with (Path.home() / 'rollout.jsonl').open('w') as f:
    for kind, payload in [('session_meta', {'id':'fixture-session'}), ('event_msg',
            {'type':'token_count','info':{'total_token_usage':{'input_tokens':15}}})]:
        print(json.dumps(dict(type=kind,payload=payload,timestamp='2026-01-01T00:00:00Z')), file=f)
"""
        args = self.args
        roster = str(args.cohort)
        attempt = self.attempt.with_name("rehearsal")
        run = str(attempt / "output" / run_id)
        mapping = str(attempt / "mapping.json")
        usage = str(attempt / "usage.json")
        with contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(main(["register", roster, "--id", "rehearsal", "--model", args.model,
                "--runner", "Codex", "--benchmark", args.benchmark, "--agent-revision", self.revision,
                "--prompt", str(self.prompt)]), 0)
            self.assertEqual(main(["launch", roster, "--id", "rehearsal", "--agent", str(self.repo),
                "--prompt", str(self.prompt), "--config", str(args.config),
                "--exec", "/usr/bin/python3", "-c", mock, run_id]), 0)
            self.assertEqual(main(["capture", "--id", "rehearsal", "--runner", "codex", "--session-id",
                "fixture-session", "--source", str(attempt / "home/rollout.jsonl"), "--output", usage]), 0)
            self.assertEqual(main(["map", "--run", run, "--output", mapping]), 0)
            self.assertEqual(main(["score", "--cohort", roster, "--id", "rehearsal", "--run", run,
                "--artifacts", mapping, "--telemetry", usage, "--save"]), 1, log.getvalue())
            self.assertEqual(main(["summarize", roster]), 0)
        report = json.loads((self.base / "rehearsal.score.json").read_bytes())
        self.assertEqual(report["attempt_id"], "rehearsal")
        self.assertEqual(report["metrics"]["values"]["input_tokens"], 15)
        self.assertIsNone(report["metrics"]["values"]["output_tokens"])
