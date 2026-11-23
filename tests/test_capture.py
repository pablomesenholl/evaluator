import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from argparse import Namespace

from evaluator import capture, cohort, register
from evaluator.cli import main
from evaluator.metrics import verify_capture


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "source"

    def rollout(self, events):
        with self.path.open("w") as f:
            for kind, payload in [("session_meta", {"id": "session"})] + events:
                print(json.dumps(dict(type=kind, payload=payload, timestamp="2026-11-17T22:00:00Z")), file=f)
        return capture.export("codex", "session", "a", self.path)

    def test_codex_cumulative_multiple_turns_duplicates_and_resume(self):
        usage = {"input_tokens": 40, "cached_input_tokens": 30, "output_tokens": 7,
                 "reasoning_output_tokens": 2, "total_tokens": 47}
        record = ("token_usage_record", dict(response_id="r1", usage=usage, thread_token_usage=usage))
        snap = ("event_msg", {"type": "token_count", "info": {"total_token_usage": usage}})
        end = ("event_msg", {"type": "task_complete"})
        start = ("event_msg", {"type": "task_started"})
        total = {k: v*2 for k,v in usage.items()}
        result = self.rollout([start, record, record, snap, end, start,
                               ("token_usage_record", dict(response_id="r2", usage=usage,
                                                           thread_token_usage=total)), end])
        self.assertEqual(result["input_tokens"], 80)
        self.assertEqual(result["total_tokens"], 94)
        self.assertEqual(result["cached_tokens"], 60)
        self.assertEqual(result["model_responses"], 2)
        self.assertEqual(result["status"], "completed")

    def test_older_rollout_and_invalid_evidence(self):
        def snapshot(n):
            return ("event_msg", dict(type="token_count", info={"total_token_usage": {"input_tokens": n}}))
        result = self.rollout([snapshot(15), snapshot(15)])
        self.assertEqual(result["input_tokens"], 15)
        self.assertNotIn("model_responses", result)
        self.assertNotIn("output_tokens", result)
        with self.assertRaisesRegex(ValueError, "decreased"):
            self.rollout([snapshot(15), snapshot(5)])
        with self.assertRaisesRegex(ValueError, "session mismatch"):
            capture.export("codex", "wrong", "a", self.path)
        with self.assertRaisesRegex(ValueError, "no recorded"):
            self.rollout([])

    def test_minimax_aggregation_exact_session_and_null_coverage(self):
        db = sqlite3.connect(self.path)
        db.executescript("""
        create table local_runtime_token_usage(session_id, model, input_tokens, output_tokens,
          reasoning_tokens, cache_read_tokens, cache_write_tokens);
        insert into local_runtime_token_usage values ('abc','m',5,1,0,30,null),('abc','m',4,2,0,8,0),
          ('other','m',50,40,0,6,0);
        create table local_runtime_message_rows(session_id,role,created_at_ms,data_json);
        insert into local_runtime_message_rows values ('abc','user',100,'{}'),
          ('abc','assistant',5100,'{"tool_calls":[{},{}]}');
        """)
        db.close()
        observed = capture.export("minimax", "abc", "test-1", self.path)
        self.assertEqual((observed["input_tokens"], observed["output_tokens"], observed["cached_tokens"]),
                         (9, 3, 38))
        self.assertEqual((observed["wall_seconds"], observed["tool_calls"]), (5, 2))
        self.assertNotIn("cache_write_tokens", observed)
        with self.assertRaisesRegex(ValueError, "no MiniMax usage"):
            capture.export("minimax", "missing", "a", self.path)

    def test_register_replay_and_failure(self):
        self.path.write_text("same prompt")
        roster = self.root / "roster.json"
        args = Namespace(id="attempt", runner="Codex", model="gpt", agent_revision="rev",
                         cohort=roster, report=None, benchmark="dba-cof", prompt=self.path)
        first = register.register(args)
        self.assertEqual(first, register.register(args))
        self.assertEqual(cohort.summarize(roster)["unknown"], 1)
        self.path.write_text("different")
        with self.assertRaisesRegex(ValueError, "conflicting"):
            register.register(args)
        usage = self.root / "telemetry.json"
        register.write_json(usage, {"format": "runner-metrics-v1", "attempt_id": "attempt",
                                    "input_tokens": 100, "runner": "codex"})
        self.assertEqual(main(["fail", str(roster), "--id", "attempt", "--reason", "timeout",
                               "--telemetry", str(usage)]), 0)
        summary = cohort.summarize(roster)
        self.assertEqual(summary["failures"], 1)
        self.assertEqual(summary["measured_means"]["input_tokens"]["mean"], 100)

    def test_capture_binding(self):
        with self.assertRaisesRegex(ValueError, "attempt_id"):
            verify_capture({"attempt_id": "other"}, "mine", {})
        with self.assertRaisesRegex(ValueError, "model"):
            verify_capture({"models": ["observed"]}, "a", {"model": "registered"})
