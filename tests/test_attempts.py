import json
from pathlib import Path
import tempfile
import unittest

from evaluator import cohort, dba, metrics
from evaluator.artifacts import Artifacts
from evaluator.cli import score


class AttemptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, name, obj):
        path = self.root / name
        path.write_text(json.dumps(obj))
        return path

    def test_usage_and_coverage(self):
        record = {"model_usage": [{"request": 1, "prompt_tokens": 51, "output_tokens": 7}],
                  "model_requests": 1, "elapsed_seconds": 5, "tool_calls": 0}
        result = metrics.runner_metrics(record, None)
        self.assertEqual(result["input_tokens"], 51)
        self.assertNotIn("cached_tokens", result)
        record["model_requests"] = 2
        partial = metrics.runner_metrics(record, None)
        self.assertNotIn("input_tokens", partial)
        self.assertEqual(partial["wall_seconds"], 5)
        with self.assertRaises(ValueError):
            metrics.runner_metrics({"format": "runner-metrics-v1", "wall_seconds": -1}, None)

    def test_audit_selection(self):
        rec = {"sessions": {"precise": {"usage": {"input_tokens": 22, "cache_read_tokens": 202,
                                                  "responses": 3},
                                        "elapsed_seconds": 102, "tool_counts": {"edit": 2, "read": 3}}}}
        result = metrics.runner_metrics(rec, "precise")
        self.assertEqual((result["model_responses"], result["tool_calls"], result["cached_tokens"]),
                         (3, 5, 202))
        self.assertNotIn("total_tokens", result)

    def test_timing_and_parser_chains(self):
        parsers = []
        for i, (ok, key) in enumerate([(False, "a"), (False, "a"), (True, "b"), (True, "c")]):
            filename = f"p{i}.json"
            self.write(filename, {"mode": "parse-only", "success": ok, "input_digest": key})
            parsers.append(filename)
        (self.root / "time").write_text(" ranks Wall tot\nmainTimer.... 1 3.4\nmainTimer.... 1 3.4 3.4 3.4")
        mapping = {"files": {}, "opalx_timings": {"job": "time"}, "parser_chains": [parsers]}
        measured = metrics.collect(Artifacts(self.root, mapping), mapping, None, None)
        self.assertFalse(measured["diagnostics"])
        vals = measured["values"]
        self.assertEqual((vals["parser_attempts"], vals["parser_repair_iterations"]), (4, 1))
        self.assertEqual(vals["opalx_job_seconds_sum"], 3.4)
        mapping["opalx_timings"]["duplicate"] = "time"
        vals = metrics.collect(Artifacts(self.root, mapping), mapping, None, None)["values"]
        self.assertIsNone(vals["opalx_job_seconds_sum"])

    def test_dba_profile(self):
        reference_path = Path(dba.__file__).parent / "references/historical/dba-cof-v1.json"
        ref = json.loads(reference_path.read_text())
        scale = [1, ref["design_p_mc"], 1, ref["design_p_mc"]]
        matrix = [[val * scale[i]/scale[j] for j, val in enumerate(row)]
                  for i, row in enumerate(ref["slope_map"])]
        files = {"comparison": "comparison.json"}
        rows = []
        cases = {"nominal": "n", "displaced": "d"}
        for case, tag in cases.items():
            data = dict(converged=True, matrix=matrix, source={"path": tag},
                        coordinate_order=dba.ORDER, units=dba.UNITS)
            self.write(tag, data)
            files[case + "_orbit"] = tag
            rows.append(dict(simulation=tag, coordinates=[0]*4, residual=[0]*4, stability="STABLE",
                             fractional_tunes_xy=[1-q for q in ref["principal_tunes"]], source=tag))
        comp = dict(coordinate_order=dba.ORDER, units=dba.UNITS, rows=rows,
                    same_orbit_within_solver_tolerances=True)
        self.write("comparison.json", comp)
        mapping = self.write("map", dict(benchmark="dba-cof", files=files, dba_cases=cases))
        self.assertEqual(score(self.root, mapping, reference_path=reference_path)["physics_verdict"], "pass")
        rows[0]["residual"][0] = ref["closure_position_m"]
        rows[1]["fractional_tunes_xy"][1] = 0.0
        matrix[0][0] += .01
        self.write("d", data)
        self.write("comparison.json", comp)
        report = score(self.root, mapping, reference_path=reference_path)
        self.assertEqual(report["physics_verdict"], "fail")
        self.assertCountEqual([r["check"] for r in report["checks"] if r["verdict"] == "fail"],
                              ["nominal_residual_x", "displaced_principal_qy", "displaced_fractional_qy", "displaced_max_map_error"])
        rows[1]["fractional_tunes_xy"] = None
        self.write("comparison.json", comp)
        self.assertEqual(score(self.root, mapping, reference_path=reference_path)["physics_verdict"], "unscorable")

    def test_cohort_with_failed_unknown_and_duplicate_attempts(self):
        self.write("score", dict(attempt_id="a", benchmark="dba-cof", declared_run_provenance={},
                                 metrics={"values": {"wall_seconds": 4}},
                                 end_to_end={"status": "success", "reason": "complete"}))
        attempts = [{"id": "a", "report": "score"}, {"id": "b", "failure_reason": "cancelled"},
                    {"id": "c", "report": "missing.json"}]
        path = self.write("roster", {"attempts": attempts})
        report = cohort.summarize(path)
        self.assertEqual(report["confirmed_success_rate"], 1/3)
        self.assertEqual(report["possible_success_rate"], 2/3)
        self.assertEqual(report["measured_means"]["wall_seconds"], {"measured_attempts": 1, "mean": 4})
        self.write("roster", {"attempts": attempts + [attempts[0]]})
        with self.assertRaisesRegex(ValueError, "duplicate"):
            cohort.summarize(path)

    def test_workflow_requirements(self):
        checks = [{"verdict": "pass"}]
        delivery = {"manifest": {"status": "present", "reported_analysis_status": "complete"},
                    "final_report": {"status": "unavailable"}}
        self.assertEqual(cohort.outcome(checks, delivery, "completed")["status"], "unknown")
        delivery["final_report"]["status"] = "present"
        self.assertEqual(cohort.outcome(checks, delivery, "completed")["status"], "success")
        self.assertEqual(cohort.outcome(checks, delivery, "completed", "failed")["status"], "failed")

    def test_manifest_completion_aliases_preserve_original_status_and_legacy_policy(self):
        checks = [{"verdict": "pass"}]
        for status in ("success", " SUCCESS ", "Complete", "completed", "PASS", "pass"):
            with self.subTest(status=status):
                delivery = {"manifest": {"status": "present", "reported_analysis_status": status}}
                self.assertEqual(cohort.outcome(checks, delivery, "completed")["status"], "success")
                self.assertEqual(delivery["manifest"]["reported_analysis_status"], status)
        delivery = {"manifest": {"status": "present", "reported_analysis_status": "success"}}
        self.assertEqual(cohort.outcome(checks, delivery, "completed", completion_policy="manifest-status-v1")["status"], "unknown")

    def test_success_alias_never_bypasses_missing_evidence_or_known_failures(self):
        delivery = {"manifest": {"status": "present", "reported_analysis_status": "success"}}
        self.assertEqual(cohort.outcome([{"verdict": "fail"}], delivery, "completed")["status"], "failed")
        self.assertEqual(cohort.outcome([{"verdict": "unscorable"}], delivery, "completed")["status"], "unknown")
        self.assertEqual(cohort.outcome([{"verdict": "pass"}], delivery, None)["status"], "unknown")
        self.assertEqual(cohort.outcome([{"verdict": "pass"}], delivery, "completed", "failed")["status"], "failed")
        delivery["final_report"] = {"status": "unavailable"}
        self.assertEqual(cohort.outcome([{"verdict": "pass"}], delivery, "completed")["status"], "unknown")

    def test_unknown_and_failed_manifest_statuses_do_not_become_success(self):
        for status in (None, "", "finished", "ok", {"status": "success"}):
            delivery = {"manifest": {"status": "present", "reported_analysis_status": status}}
            self.assertEqual(cohort.outcome([{"verdict": "pass"}], delivery, "completed")["status"], "unknown")
        for status in ("FAILED", " Cancelled ", "incomplete"):
            delivery = {"manifest": {"status": "present", "reported_analysis_status": status}}
            self.assertEqual(cohort.outcome([{"verdict": "pass"}], delivery, "completed")["status"], "failed")
