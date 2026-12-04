"""Analysis exports preserve scored failures, missing data and native accounting."""

import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HAS_PANDAS = importlib.util.find_spec("pandas") is not None
if HAS_PANDAS:
    import pandas as pd
    from results.collect import collect, export, token_columns


@unittest.skipUnless(HAS_PANDAS, "Optional results export tests need pandas; see results/README.md")
class ResultsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def collect(self, cohorts):
        return collect(cohorts)

    def cohort(self, name, runner="codex", verdict="pass", partial=None):
        root = self.root / name
        ident = "attempt-01"
        attempt = root / "benchmark-runs" / ident
        provenance = dict(runner=runner, model="model-" + runner, agent_revision="abc",
                          prompt_sha256="prompt", registered_at="2026-01-01", session_id=name)
        entry = {key: value for key, value in provenance.items() if key != "session_id"}
        entry.update(id=ident, benchmark="fodo-no-spacecharge-vague", report="attempt.score.json")
        values = dict(input_tokens=100, cached_tokens=60, output_tokens=None, parser_attempts=0,
                      wall_seconds=12, opalx_job_seconds_sum=None, opalx_timed_subtotal_seconds=2)
        usage = dict(attempt_id=ident, session_id=name,
                     accounting="codex_thread_cumulative" if runner == "codex" else "minimax_session_usage_rows")
        usage_file = self.write(attempt / "usage.json", usage)
        score = dict(schema_version=2, attempt_id=ident, benchmark=entry["benchmark"],
                     declared_run_provenance=provenance, physics_verdict=verdict,
                     end_to_end=dict(status="failed" if verdict == "fail" else "unknown", reason="test"),
                     metrics=dict(values=values, diagnostics=[], opalx_jobs_seconds={"job": 2}),
                     checks=[dict(check="envelope_curve_x", verdict=verdict, observed=0, tolerance=3)],
                     supplemental_checks=[dict(check="snapshot", verdict="unscorable", diagnostic="no file")],
                     physics_diagnostics=[dict(check="correlation", observed=0.8)],
                     delivery=dict(final_report=dict(status="missing")),
                     sources=dict(runner_record=dict(sha256=hashlib.sha256(usage_file.read_bytes()).hexdigest(),
                                                     accounting=usage["accounting"])))
        self.write(root / entry["report"], score)
        self.write(attempt / "launch.json", dict(id=ident, **provenance, launcher_wall_seconds=15,
                                                started_at="start", termination="runner_exited"))
        if partial is not None:
            event = dict(type="exec.result", sessionId=name, usageIncomplete=partial, status="completed")
            (attempt / "stdout.log").write_text("non-JSON diagnostic\n" + json.dumps(event) + "\n")
        self.write(attempt / "simulation-trials.json",
                   dict(scope="saved trials only", cof_results=[dict(simulation="001", stability="UNSTABLE"),
                                                               dict(simulation="002", stability="STABLE")],
                        parser_results=[dict(success=False)]))
        (attempt / "scoring-review.md").write_text("A repaired input; final report missing.\n")
        # Provisional/orphan files must not enter the registered sample.
        self.write(root / "ignored.score.provisional.json", score)
        return self.write(root / "cohort.json", dict(attempts=[entry]))

    def test_combines_models_without_filtering_physics_failures(self):
        codex = self.cohort("official", verdict="fail")
        minimax = self.cohort("capability", runner="minimax", partial=True)
        tables, manifest = self.collect([codex, minimax])
        self.assertEqual(len(tables["runs"]), 2)
        self.assertEqual(len(tables["codex"]), 1)
        self.assertEqual(len(tables["minimax"]), 1)
        row = tables["codex"].iloc[0]
        self.assertEqual(row.physics_verdict, "fail")
        self.assertEqual(row.end_to_end_status, "failed")
        self.assertEqual(row.input_tokens_uncached, 40)
        self.assertEqual(tables["minimax"].iloc[0].input_tokens_with_cache_read, 160)
        self.assertTrue(tables["minimax"].iloc[0].usage_incomplete)
        self.assertEqual(row.wall_seconds, 12)
        self.assertEqual(row.launcher_wall_seconds, 15)
        self.assertEqual(row.saved_cof_result_count, 2)
        self.assertEqual(row.saved_cof_not_stable_count, 1)
        self.assertEqual(row['physics__envelope_curve_x__observed'], 0)
        self.assertEqual(row['physics__envelope_curve_x__verdict'], 'fail')
        self.assertEqual(row['diagnostic__correlation__observed'], .8)
        self.assertEqual(row['supplemental__snapshot__verdict'], 'unscorable')
        self.assertIn("repaired", row.scoring_review)
        self.assertEqual(row.scoring_review_revision, "original")
        self.assertEqual(len(tables["checks"]), 4)
        self.assertEqual(set(tables["checks"].scope), {"primary", "supplemental"})
        self.assertEqual(len(tables["simulation_trials"]), 4)
        self.assertEqual(len(tables["physics_diagnostics"]), 2)
        self.assertIn(str(codex.resolve()), manifest["input_sha256"])

    def test_missing_values_zero_and_csv_roundtrip(self):
        cohort = self.cohort("official", runner="minimax", partial=False)
        tables, manifest = self.collect([cohort])
        row = tables["runs"].iloc[0]
        self.assertTrue(pd.isna(row.output_tokens))
        self.assertTrue(pd.isna(row.opalx_job_seconds_sum))
        self.assertEqual(row.parser_attempts, 0)
        self.assertFalse(row.usage_incomplete)
        before = cohort.read_bytes()
        output = self.root / "data"
        output.mkdir()
        for filename in ("exclusions.csv", "unscored.csv"):
            (output / filename).write_text("obsolete export\n")
        export(tables, manifest, output)
        self.assertFalse((output / "exclusions.csv").exists())
        self.assertFalse((output / "unscored.csv").exists())
        loaded = pd.read_csv(output / "runs.csv")
        self.assertTrue(pd.isna(loaded.iloc[0].output_tokens))
        self.assertEqual(loaded.iloc[0].parser_attempts, 0)
        self.assertEqual(cohort.read_bytes(), before)
        self.assertEqual(json.loads((output / "manifest.json").read_text())["tables"]["runs"]["rows"], 1)

    def test_reviewed_repairs_are_loaded_for_both_fodo_and_dba_with_hash_verification(self):
        for family, benchmark in (("fodo", "fodo-no-spacecharge-vague"), ("dba", "dba-cof")):
            with self.subTest(family=family), patch("results.collect.ROOT", self.root):
                cohort = self.cohort(family)
                roster = json.loads(cohort.read_text())
                roster["attempts"][0]["benchmark"] = benchmark
                self.write(cohort, roster)
                review = self.write(self.root / "results/evidence" / family / "input-repairs/attempt-01.json",
                                    dict(attempt_id="attempt-01", review_status="complete",
                                         repairs=[dict(id="geometry", layer=2)], review_note="Numerical studies excluded."))
                report_path = cohort.parent / "attempt.score.json"
                report = json.loads(report_path.read_text())
                report["benchmark"] = benchmark
                report["sources"]["input_repair_review"] = dict(sha256=hashlib.sha256(review.read_bytes()).hexdigest())
                self.write(report_path, report)
                tables, _ = self.collect([cohort])
                self.assertEqual(tables["runs"].iloc[0].input_repair_review_status, "complete")
                self.assertEqual(tables["input_repairs"].iloc[0].id, "geometry")
                review.write_text("{}")
                with self.assertRaisesRegex(ValueError, "changed reviewed input-repair evidence"):
                    self.collect([cohort])

    def test_exclusions_and_unscored_are_not_collected(self):
        cohort = self.cohort("official")
        roster = json.loads(cohort.read_text())
        missing = dict(roster["attempts"][0], id="not-scored", report="missing.score.json")
        roster["attempts"].append(missing)
        roster["excluded_attempts"] = [dict(registration=dict(missing, id="removed"), reason="network timeout")]
        self.write(cohort, roster)
        tables, _ = self.collect([cohort])
        self.assertEqual(len(tables["runs"]), 1)
        self.assertNotIn("exclusions", tables)
        self.assertNotIn("unscored", tables)
        for frame in tables.values():
            self.assertLessEqual(set(frame.attempt_id), {"attempt-01"})

    def test_rejects_conflicting_registration_and_duplicate_sessions(self):
        cohort = self.cohort("official")
        roster = json.loads(cohort.read_text())
        roster["attempts"][0]["model"] = "different"
        self.write(cohort, roster)
        with self.assertRaisesRegex(ValueError, "model differs"):
            self.collect([cohort])
        cohort = self.cohort("official")
        with self.assertRaisesRegex(ValueError, "Duplicate registration"):
            self.collect([cohort, cohort])
        other = self.cohort("other")
        for filename in ["attempt.score.json", "benchmark-runs/attempt-01/launch.json"]:
            path = other.parent / filename
            data = json.loads(path.read_text())
            target = data.get("declared_run_provenance", data)
            target["session_id"] = "official"
            self.write(path, data)
        with self.assertRaisesRegex(ValueError, "duplicate score or native session"):
            self.collect([cohort, other])

    def test_detects_changed_capture_and_mismatched_native_session(self):
        cohort = self.cohort("official", runner="minimax", partial=True)
        usage = cohort.parent / "benchmark-runs/attempt-01/usage.json"
        usage.write_text(usage.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "capture changed since scoring"):
            self.collect([cohort])
        cohort = self.cohort("official", runner="minimax", partial=True)
        stdout = cohort.parent / "benchmark-runs/attempt-01/stdout.log"
        stdout.write_text(stdout.read_text().replace('"sessionId": "official"', '"sessionId": "other"'))
        with self.assertRaisesRegex(ValueError, "native session differs"):
            self.collect([cohort])

    def test_unknown_cache_accounting_stays_missing(self):
        self.assertEqual(token_columns(dict(input_tokens=100, cached_tokens=20), "unknown"),
                         dict(input_tokens_uncached=None, input_tokens_with_cache_read=None))
        self.assertIsNone(token_columns(dict(input_tokens=100), "minimax_session_usage_rows")["input_tokens_with_cache_read"])
        with self.assertRaisesRegex(ValueError, "exceed inclusive"):
            token_columns(dict(input_tokens=10, cached_tokens=20), "codex_thread_cumulative")

    def test_numeric_physics_columns_do_not_turn_booleans_into_measurements(self):
        cohort = self.cohort("official")
        path = cohort.parent / "attempt.score.json"
        score = json.loads(path.read_text())
        score["checks"].append(dict(check="stable", verdict="pass", observed=True, reference=True))
        self.write(path, score)
        tables, _ = self.collect([cohort])
        checks = tables["checks"].set_index("check")
        self.assertEqual(checks.loc["envelope_curve_x", "observed_numeric"], 0)
        self.assertTrue(pd.isna(checks.loc["stable", "observed_numeric"]))
        self.assertTrue(checks.loc["stable", "observed"])

    def test_registered_report_is_authoritative_and_old_score_copies_are_ignored(self):
        cohort = self.cohort("official")
        path = cohort.parent / "attempt.score.json"
        score = json.loads(path.read_text())
        score["scoring_revision"] = "fodo-physics-v2"
        score["completion_policy"] = "manifest-status-v2"
        score["checks"] = [dict(check="tracking_distance_error", observed=-.003, unit="m", verdict="pass"),
                           dict(check="absolute_normalized_emittance_error_x", observed=2.5, unit="%", peak_s_m=.5, verdict="pass")]
        self.write(path, score)
        self.write(cohort.parent / "scores-obsolete" / path.name, dict(score, physics_verdict="fail"))
        tables, manifest = collect([cohort])
        row = tables["runs"].iloc[0]
        self.assertEqual(row.scoring_revision, "fodo-physics-v2")
        self.assertEqual(row.tracking_distance_error_m, -.003)
        self.assertEqual(row.absolute_normalized_emittance_error_x_pct, 2.5)
        self.assertEqual(row.absolute_normalized_emittance_error_x_peak_s_m, .5)
        self.assertEqual(row.completion_policy, "manifest-status-v2")
        self.assertEqual(row.score_path, str(path))
        self.assertEqual(row.physics_verdict, "pass")
        self.assertEqual(manifest["score_selection"], "registered_reports")
        self.assertEqual(row.scoring_review_revision, "fodo-physics-v2")
        self.assertFalse(tables["checks"]["check"].str.contains("exit_size").any())

    def test_dba_categories_keep_signed_details_without_extra_primary_categories(self):
        cohort = self.cohort("official")
        roster = json.loads(cohort.read_text())
        roster["attempts"][0]["benchmark"] = "dba-lattice"
        self.write(cohort, roster)
        path = cohort.parent / "attempt.score.json"
        score = json.loads(path.read_text())
        score.update(benchmark="dba-lattice", scoring_revision="dba-lattice-physics-v2")
        score["checks"] = [dict(check="opalx_full_tune_error", observed=.0005, reference=0,
            unit="turns/turn", tolerance=.001, verdict="pass", complete_evidence=True,
            measurements=[dict(check="y", observed=-.0005, reference=0, verdict="pass", unit="turns/turn",
                               difference_from_reported_model=-.0004)])]
        score["physics_diagnostics"] = [dict(check="periodic_horizontal_dispersion_error", observed=4.,
            verdict="diagnostic", contributes_to_physics_success=False,
            measurements=[dict(check="matched", observed=4., unit="m", verdict="diagnostic")])]
        self.write(path, score)
        tables, _ = collect([cohort])
        row = tables["runs"].iloc[0]
        self.assertEqual(row.primary_checks, 1)
        self.assertEqual(row["physics__opalx_full_tune_error__y__observed"], -.0005)
        self.assertTrue(row["physics__opalx_full_tune_error__complete_evidence"])
        self.assertEqual(row["physics__opalx_full_tune_error__y__difference_from_reported_model"], -.0004)
        self.assertEqual(row["diagnostic__periodic_horizontal_dispersion_error__matched__observed"], 4.)
        details = tables["physics_measurements"]
        self.assertEqual(len(details), 2)
        self.assertEqual(set(details.scope), {"primary", "diagnostic"})
        self.assertEqual(details.loc[details.scope == "primary", "observed_numeric"].iloc[0], -.0005)


if __name__ == "__main__":
    unittest.main()
