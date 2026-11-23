import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from evaluator import register, turns, metrics
from evaluator.artifacts import Artifacts
from evaluator.cli import main


class TurnsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.log = self.root/"events"
        self.run = self.root/"run"
        self.run.mkdir()
        self.mapping = self.root/"artifacts.json"
        self.mapping.write_text(json.dumps({"run_id":"run","files":{}}))

    def event(self, sec, kind, **payload):
        obj = {"timestamp":f"2026-01-01T00:00:{sec:02d}Z","type":kind,"payload":payload}
        with self.log.open("a") as stream:
            print(json.dumps(obj),file=stream)

    def add_turn(self, tid, start, end, aborted=False):
        self.event(start,"event_msg",type="task_started",turn_id=tid)
        usage = {"input_tokens":5,"cached_input_tokens":3,"output_tokens":2,"total_tokens":7}
        for _ in range(2):
            self.event(start+1,"token_usage_record",turn_id=tid,thread_id="sid",response_id="r"+tid,
                       usage=usage,turn_token_usage=usage)
        self.event(end,"event_msg",type="turn_aborted" if aborted else "task_complete",turn_id=tid)

    def test_freeze_binding_and_follow_up(self):
        self.event(0,"session_meta",id="sid")
        self.add_turn("one",0,4)
        self.add_turn("two",10,18,True)
        args = ["bind","--run",str(self.run),"--artifacts",str(self.mapping),"--runner","codex",
                "--source",str(self.log),"--session-id","sid","--turn-id","one","--turn-id","two"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(args),0)
        path = self.mapping.with_suffix(".binding.json")
        before = turns.read_binding(path)
        self.add_turn("other",30,42)
        observed, intervals = turns.codex_measure(self.log,"sid",["one","two"])
        self.assertEqual(observed["source_sha256"],before["source_sha256"])
        self.assertEqual(before["input_tokens"],10)
        self.assertEqual(before["model_responses"],2)
        self.assertEqual(before["deduplicated_response_rows"],2)
        self.assertEqual(before["status"],"cancelled")
        self.assertEqual(before["wall_seconds"],12)
        self.assertEqual(before["attempt_elapsed_seconds"],18)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(["score","--run",str(self.run),"--artifacts",str(self.mapping),"--json"])
        self.assertEqual(json.loads(output.getvalue())["metrics"]["values"]["input_tokens"],10)
        with self.assertRaises(ValueError):
            turns.codex_measure(self.log,"wrong",["one"])
        with self.assertRaises(ValueError):
            turns.codex_measure(self.log,"sid",["wrong"])

    def test_conflicting_response_and_missing_boundary(self):
        self.event(0,"session_meta",id="sid")
        self.add_turn("one",0,4)
        self.event(5,"token_usage_record",turn_id="one",response_id="rone",usage={"input_tokens":9})
        with self.assertRaisesRegex(ValueError,"conflicting"):
            turns.codex_measure(self.log,"sid",["one"])
        self.event(6,"event_msg",type="task_started",turn_id="two")
        with self.assertRaisesRegex(ValueError,"unfinished"):
            turns.codex_measure(self.log,"sid",["two"])

    def test_turn_cumulative_only_and_ambiguous_auto_selection(self):
        from argparse import Namespace
        self.event(0,"session_meta",id="sid",cwd=str(self.root))
        (self.run/"prompt").mkdir()
        (self.run/"prompt/input-prompt.md").write_text("benchmark question")
        for i,tid in enumerate(("a","b")):
            self.event(i*10,"event_msg",type="task_started",turn_id=tid)
            self.event(i*10+1,"event_msg",type="user_message",message="benchmark question run")
            self.event(i*10+2,"token_usage_record",turn_id=tid,turn_token_usage={"input_tokens":8})
            self.event(i*10+3,"event_msg",type="task_complete",turn_id=tid)
        args = Namespace(run=self.run, turn_id=None, session_id="sid", runner="codex", source=self.log)
        with self.assertRaisesRegex(ValueError,"no unique"):
            turns.bind(args)
        observed,_ = turns.codex_measure(self.log,"sid",["a"])
        self.assertEqual(observed["input_tokens"],8)
        self.assertNotIn("model_responses",observed)

    def test_minimax_selected_rows_and_accounting(self):
        db = sqlite3.connect(self.log)
        db.executescript("""
        create table local_runtime_token_usage(id,session_id,turn_id,model,input_tokens,output_tokens,
            reasoning_tokens,cache_read_tokens,cache_write_tokens,raw);
        insert into local_runtime_token_usage values
        (1,'s','a','m',10,2,0,8,1,'{"input":10,"output":2,"cacheRead":8,"cacheWrite":1,"totalTokens":21}'),
        (2,'s','b','m',999,3,null,20,0,'{}');
        create table local_runtime_message_rows(id,session_id,turn_id,role,created_at_ms,data_json);
        insert into local_runtime_message_rows values
        (1,'s','a','user',1000,'{}'),(2,'s','a','assistant',2000,'{"tool_calls":[]}');
        """)
        db.close()
        result, spans = turns.mini_measure(self.log,"s",["a"])
        self.assertEqual(result["input_including_cache_tokens"],19)
        self.assertEqual(spans,[(1,2)])
        self.assertEqual(result["model_responses"],1)
        result, _ = turns.mini_measure(self.log,"s",["a","b"])
        self.assertNotIn("input_including_cache_tokens",result)
        self.assertNotIn("reasoning_tokens",result)

    def test_overlap_and_partial_job_inventory(self):
        audit = self.root/"audit.json"
        events = [dict(request_id=str(i),type=kind,timestamp=f"1970-01-01T00:00:0{sec}+00:00")
                  for i,(a,b) in enumerate([(1,5),(3,7)])
                  for kind,sec in (("requested",a),("resolved",b))]
        doc = dict(format="approval-events-v1",session_id="s",complete=True,
                   start="1970-01-01T00:00:00Z",end="1970-01-01T00:00:09Z",events=events)
        audit.write_text(json.dumps(doc))
        self.assertEqual(turns.approval_seconds(audit,"s",[(0,4),(6,8)]),4)
        events.pop()
        audit.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError,"unpaired"):
            turns.approval_seconds(audit,"s",[(0,4)])
        (self.root/"timer").write_text("mainTimer.... Wall tot = 11")
        mapping = {"files":{},"opalx_jobs":["a","b"],"opalx_timings":{"a":"timer"}}
        values = metrics.collect(Artifacts(self.root,mapping),mapping,None,None)["values"]
        self.assertEqual(values["opalx_timed_subtotal_seconds"],11)
        self.assertEqual(values["mapped_simulations"],1)
        self.assertEqual(values["identified_simulations"],2)
        self.assertIsNone(values["opalx_job_seconds_sum"])

    def test_cohort_prohibits_reused_turn(self):
        roster = self.root/"roster.json"
        roster.write_text(json.dumps({"attempts":[dict(id=i,runner="Codex") for i in ("a","b")]}))
        record = dict(scope="selected_turns",runner="codex",session_id="s",turn_ids=["t"])
        register.record_claim(roster,"a",record)
        with self.assertRaisesRegex(ValueError,"already belongs"):
            register.record_claim(roster,"b",record)
