"""Primary FODO v2 criteria, independent errors, definitions and legacy replay."""

import csv
import json
import math
from pathlib import Path
import tempfile
import unittest

from evaluator import fodo, fodo_v2
from evaluator.cli import DEFAULT_REFERENCE, HISTORICAL_REFERENCE, score


class FodoV2Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ref = json.loads(DEFAULT_REFERENCE.read_text())
        self.ref["absolute_emittance_tolerance_pct"] = 5.0
        self.curve = self.ref["curve_s_sigma_x_sigma_y_m"]
        self.rows = [dict(s=s, numParticles=10000, rms_x=x, rms_y=y,
                         emit_nx=self.ref["phase_space_reference"]["normalized_emittance_m"]["x"],
                         emit_ny=self.ref["phase_space_reference"]["normalized_emittance_m"]["y"])
                     for s, x, y in self.curve]
        self.meta = {"units": {"s": "m", "numParticles": "1", "rms_x": "m", "rms_y": "m",
                               "emit_nx": "m", "emit_ny": "m"}}
        self.mapping = {"benchmark": "fodo-no-spacecharge-precise", "emittance_source": "statistics",
                        "files": {"statistics": "statistics.csv", "statistics_metadata": "statistics.json"}}

    def result(self, rows=None, vague=False):
        rows = self.rows if rows is None else rows
        with (self.root / "statistics.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        (self.root / "statistics.json").write_text(json.dumps(self.meta))
        if vague:
            self.mapping["benchmark"] = "fodo-no-spacecharge-vague"
            self.mapping["files"]["analytic_curve"] = "analytic.csv"
            self.mapping["units"] = {"analytic_curve": {"s": "m", "rms_x": "m", "rms_y": "m"}}
            if not (self.root / "analytic.csv").exists():
                with (self.root / "analytic.csv").open("w") as stream:
                    stream.write("s,rms_x,rms_y\n")
                    for s, x, y in self.curve:
                        stream.write(f"{s},{x},{y}\n")
        path = self.root / "mapping.json"
        path.write_text(json.dumps(self.mapping))
        report = score(self.root, path)
        json.dumps(report, allow_nan=False)  # Never leak NaN/Infinity into a score.
        return report, {check["check"]: check for check in report["checks"]}

    def test_exact_reference_and_no_redundant_primary_checks(self):
        report, checks = self.result()
        self.assertEqual(report["scoring_revision"], "fodo-physics-v2")
        self.assertEqual(report["physics_verdict"], "pass")
        self.assertEqual(len(checks), 7)
        self.assertFalse(any("exit_size" in key or "drift" in key or "correlation" in key for key in checks))
        self.assertEqual(checks["envelope_rms_error_x"]["grid_points"], 1001)
        self.assertEqual(checks["envelope_rms_error_x"]["cell_fraction_compared"], 1)
        self.assertEqual(checks["absolute_normalized_emittance_error_x"]["observed"], 0)
        self.assertEqual(report["physics_diagnostics"][0]["observed"], 0)

    def test_wrong_envelope_and_constant_wrong_absolute_emittance(self):
        for row in self.rows:
            row["rms_x"] *= 1.10
            row["emit_ny"] *= 1.10
        report, checks = self.result()
        self.assertEqual(report["physics_verdict"], "fail")
        self.assertAlmostEqual(checks["envelope_rms_error_x"]["observed"], 10)
        self.assertAlmostEqual(checks["absolute_normalized_emittance_error_y"]["observed"], 10)
        drift = next(item for item in report["physics_diagnostics"] if item["check"].endswith("_y"))
        self.assertEqual(drift["observed"], 0)

    def test_absolute_error_uses_interior_maximum_and_records_position(self):
        self.rows[500]["emit_nx"] *= 1.06
        report, checks = self.result()
        self.assertEqual(report["physics_verdict"], "fail")
        check = checks["absolute_normalized_emittance_error_x"]
        self.assertAlmostEqual(check["observed"], 6)
        self.assertEqual(check["peak_s_m"], 1)

    def test_drift_is_diagnostic_not_a_primary_limit(self):
        self.rows[600]["emit_nx"] *= 1.04
        report, checks = self.result()
        self.assertEqual(report["physics_verdict"], "pass")
        self.assertAlmostEqual(checks["absolute_normalized_emittance_error_x"]["observed"], 4)
        self.assertAlmostEqual(report["physics_diagnostics"][0]["observed"], 4)
        self.assertFalse(report["physics_diagnostics"][0]["contributes_to_physics_success"])

    def test_partial_cell_is_compared_on_reference_grid_without_extrapolation(self):
        rows = self.rows[10:-10]
        report, checks = self.result(rows)
        self.assertEqual(report["physics_verdict"], "pass")
        env = checks["envelope_rms_error_x"]
        self.assertEqual(env["comparison_interval_m"], [0.02, 1.98])
        self.assertEqual(env["grid_points"], 981)
        self.assertAlmostEqual(env["cell_fraction_compared"], .98)
        self.assertFalse(env["complete_cell_covered"])
        self.assertTrue(env["coverage_accepted"])

    def test_distance_failure_does_not_hide_continuous_errors(self):
        rows = self.rows[:-100]
        report, checks = self.result(rows)
        self.assertEqual(report["physics_verdict"], "fail")
        self.assertAlmostEqual(checks["tracking_distance_error"]["observed"], -.2)
        self.assertEqual(checks["tracking_distance_error"]["final_statistics_s_m"], 1.8)
        self.assertEqual(checks["envelope_rms_error_x"]["observed"], 0)
        self.assertEqual(checks["absolute_normalized_emittance_error_y"]["observed"], 0)

    def test_entrance_and_gap_failures_leave_metrics_available(self):
        rows = self.rows[30::50] + [self.rows[-1]]
        report, checks = self.result(rows)
        self.assertEqual(checks["tracking_coverage"]["verdict"], "fail")
        self.assertFalse(checks["tracking_coverage"]["requirements"]["entrance_within_window"])
        self.assertFalse(checks["tracking_coverage"]["requirements"]["maximum_gap_within_limit"])
        self.assertIsNotNone(checks["envelope_rms_error_x"]["observed"])
        self.assertIsNotNone(checks["absolute_normalized_emittance_error_x"]["observed"])
        self.assertEqual(report["physics_verdict"], "fail")

    def test_population_losses_and_invalid_counts(self):
        for value in (9999, 0, 10000.5, float("nan")):
            with self.subTest(value=value):
                rows = [dict(row) for row in self.rows]
                rows[500]["numParticles"] = value
                report, checks = self.result(rows)
                self.assertEqual(checks["particle_conservation"]["verdict"], "fail")
                self.assertEqual(checks["envelope_rms_error_x"]["observed"], 0)
                self.assertEqual(checks["absolute_normalized_emittance_error_x"]["observed"], 0)

    def test_vague_population_is_free_but_precise_is_prescribed(self):
        for row in self.rows:
            row["numParticles"] = 50000
        report, _ = self.result()
        self.assertEqual(report["physics_verdict"], "fail")
        report, checks = self.result(vague=True)
        self.assertEqual(report["physics_verdict"], "pass")
        self.assertEqual(len(checks), 9)
        self.assertFalse(any(key.startswith("derived_") for key in checks))

    def test_inclusive_50mm_endpoint_and_larger_overshoot(self):
        for final, expected in ((2.05, "pass"), (2.05001, "fail")):
            with self.subTest(final=final):
                rows = [*self.rows, {**self.rows[-1], "s": final}]
                report, checks = self.result(rows)
                self.assertEqual(checks["tracking_distance_error"]["verdict"], expected)
                self.assertAlmostEqual(checks["tracking_distance_error"]["observed"], final-2)
                self.assertEqual(checks["envelope_rms_error_x"]["comparison_interval_m"], [0, 2])
                self.assertEqual(checks["envelope_rms_error_x"]["observed"], 0)
        report, checks = self.result(self.rows[:-25])  # 1.95 m inclusive.
        self.assertEqual(checks["tracking_distance_error"]["verdict"], "pass")

    def test_unordered_duplicate_and_nonfinite_positions(self):
        for bad in (.2, .199, float("nan"), float("inf")):
            with self.subTest(value=bad):
                rows = [dict(row) for row in self.rows]
                rows[101]["s"] = bad
                report, checks = self.result(rows)
                self.assertEqual(checks["tracking_coverage"]["verdict"], "fail")
                self.assertEqual(checks["envelope_rms_error_x"]["verdict"], "unscorable")
                self.assertEqual(checks["absolute_normalized_emittance_error_x"]["observed"], 0)
                self.assertEqual(report["physics_verdict"], "fail")

    def test_single_sample_distance_and_emittance_are_still_recorded(self):
        report, checks = self.result([self.rows[-1]])
        self.assertEqual(checks["tracking_coverage"]["verdict"], "fail")
        self.assertEqual(checks["tracking_distance_error"]["observed"], 0)
        self.assertEqual(checks["absolute_normalized_emittance_error_x"]["observed"], 0)

    def test_geometric_or_undocumented_alias_cannot_pass_as_normalized(self):
        self.meta["columns"] = {"emit_nx": {"description": "Geometric Emittance x"}}
        report, checks = self.result()
        self.assertEqual(checks["absolute_normalized_emittance_error_x"]["verdict"], "unscorable")
        self.assertEqual(checks["absolute_normalized_emittance_error_y"]["verdict"], "pass")
        self.assertEqual(report["physics_verdict"], "unscorable")

    def test_missing_values_do_not_turn_a_subset_into_a_complete_emittance_history(self):
        self.rows[500]["emit_nx"] = float("nan")
        report, checks = self.result()
        item = checks["absolute_normalized_emittance_error_x"]
        self.assertEqual(item["observed"], 0)
        self.assertTrue(item["metric_is_lower_bound"])
        self.assertEqual(item["verdict"], "unscorable")
        self.rows[600]["emit_nx"] *= 1.10
        report, checks = self.result()
        self.assertEqual(checks["absolute_normalized_emittance_error_x"]["verdict"], "fail")
        self.assertEqual(report["physics_verdict"], "fail")

    def test_missing_particle_column_does_not_hide_envelope_or_emittance(self):
        rows = [{k:v for k,v in row.items() if k != "numParticles"} for row in self.rows]
        report, checks = self.result(rows)
        self.assertEqual(checks["particle_conservation"]["verdict"], "unscorable")
        self.assertEqual(checks["envelope_rms_error_x"]["observed"], 0)
        self.assertEqual(checks["absolute_normalized_emittance_error_y"]["observed"], 0)

    def test_analytic_comparison_requires_complete_cell_but_retains_overlap_error(self):
        self.result(vague=True)
        p = self.root / "analytic.csv"
        p.write_text("\n".join([p.read_text().splitlines()[0], *p.read_text().splitlines()[11:]]) + "\n")
        report, checks = self.result(vague=True)
        item = checks["agent_analytic_envelope_rms_error_x"]
        self.assertEqual(item["observed"], 0)
        self.assertEqual(item["verdict"], "unscorable")
        self.assertFalse(item["complete_cell_covered"])
        self.assertEqual(checks["envelope_rms_error_x"]["verdict"], "pass")

    def test_wrong_agent_analytic_curve_fails_separately(self):
        self.result(vague=True)
        with (self.root / "analytic.csv").open("w") as stream:
            stream.write("s,rms_x,rms_y\n")
            for s,x,y in self.curve:
                stream.write(f"{s},{x*1.002},{y}\n")
        report, checks = self.result(vague=True)
        self.assertEqual(checks["agent_analytic_envelope_rms_error_x"]["verdict"], "fail")
        self.assertEqual(checks["envelope_rms_error_x"]["observed"], 0)

    def test_reference_bounds_and_positive_targets_are_validated(self):
        fodo_v2.validate_reference(self.ref)
        for key in ("tracking_distance_tolerance_m", "absolute_emittance_tolerance_pct", "max_statistics_gap_m"):
            ref = dict(self.ref, **{key: 0})
            with self.assertRaises(ValueError):
                fodo_v2.validate_reference(ref)

    def test_historical_profile_and_scoring_still_work(self):
        self.result()
        old = score(self.root, self.root / "mapping.json", reference_path=HISTORICAL_REFERENCE)
        self.assertEqual(old["scoring_revision"], "fodo-physics-v1")
        self.assertTrue(any(item["check"] == "exit_size_x" for item in old["checks"]))
        legacy = json.loads(HISTORICAL_REFERENCE.read_text())
        fodo.validate_reference(legacy)

    def test_wrapped_inventory_proves_normalized_alias_and_converts_units(self):
        for row in self.rows:
            row["emit_x"] = row.pop("emit_nx") * 1e6
        self.meta["units"]["emit_x"] = "mm mrad"
        self.mapping["columns"] = {"statistics": {"emit_nx": "emit_x"}}
        self.mapping["files"]["statistics_definition"] = "definition.json"
        (self.root / "definition.json").write_text(json.dumps({"data": {"statistics": {
            "emit_x": {"description": "12 Normalized Emittance x"}}}}))
        report, checks = self.result()
        self.assertAlmostEqual(checks["absolute_normalized_emittance_error_x"]["observed"], 0)
        self.assertEqual(report["physics_verdict"], "pass")
        self.assertIn("statistics_definition", report["sources"])

    def test_cli_can_display_new_checks_and_diagnostic_drift(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from evaluator.cli import display
        report, _ = self.result()
        with redirect_stdout(StringIO()) as output:
            display(report)
        self.assertIn("diagnostic only", output.getvalue())

    def test_cli_uses_reviewed_manifest_alias_policy_and_can_replay_legacy(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from evaluator.cli import main
        self.mapping['workflow_status'] = 'completed'
        self.mapping['files']['manifest'] = 'manifest.json'
        self.mapping['run_files'] = dict(final_report='report.pdf', study_record='study.md')
        (self.root / 'manifest.json').write_text('{"data": {"status": "success"}}')
        (self.root / 'report.pdf').write_bytes(b'%PDF-test')
        (self.root / 'study.md').write_text('Completed workflow.')
        legacy, _ = self.result(vague=True)
        self.assertEqual(legacy['end_to_end']['status'], 'unknown')
        for policy, expected in ((None, 'success'), ('manifest-status-v1', 'unknown')):
            args = ['score', '--run', str(self.root), '--artifacts', str(self.root / 'mapping.json'), '--json']
            if policy:
                args.extend(['--completion-policy', policy])
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(args), 0)
            report = json.loads(output.getvalue())
            self.assertEqual(report['end_to_end']['status'], expected)
            self.assertEqual(report['delivery']['manifest']['reported_analysis_status'], 'success')
            self.assertEqual(report.get('completion_policy', 'manifest-status-v1'), policy or 'manifest-status-v2')

    def test_explicit_missing_snapshot_history_never_falls_back_to_statistics(self):
        self.mapping["emittance_source"] = "snapshots"
        report, checks = self.result()
        self.assertEqual(checks["absolute_normalized_emittance_error_x"]["verdict"], "unscorable")
        self.assertEqual(checks["envelope_rms_error_x"]["verdict"], "pass")

    def test_malformed_definition_is_missing_evidence_without_crashing(self):
        self.mapping["files"]["statistics_definition"] = "definition.json"
        (self.root / "definition.json").write_text('{"data": []}')
        report, checks = self.result()
        self.assertEqual(checks["absolute_normalized_emittance_error_x"]["verdict"], "unscorable")
        self.assertEqual(checks["envelope_rms_error_x"]["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
