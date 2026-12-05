"""Compact DBA categories retain branches, coordinate definitions and missingness."""

import copy
import hashlib
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from evaluator import dba, dba_v2, lattice
from evaluator.cli import display, score

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = ROOT / "evaluator/references"
BASELINE = ROOT / "baselines/official-20261124/calibration"


def load(path):
    return json.loads(path.read_text())


class Evidence:
    def __init__(self, roles):
        self.roles = roles

    def read(self, role):
        if role not in self.roles:
            raise ValueError("missing " + role)
        return json.dumps(self.roles[role]).encode()


class DbaV2Tests(unittest.TestCase):
    def setUp(self):
        self.cof_ref = load(REFERENCES / "dba-cof.json")
        self.lattice_ref = load(REFERENCES / "historical/dba-lattice-v2.json")
        self.cases = dict(nominal="nominal", displaced="displaced")
        scale = [1., self.cof_ref["design_p_mc"]] * 2
        native_map = [[v * scale[i] / scale[j] for j, v in enumerate(row)] for i, row in enumerate(self.cof_ref["slope_map"])]
        self.cof_roles = {}
        rows = []
        for case in dba.CASES:
            self.cof_roles[case + "_orbit"] = dict(converged=True, matrix=copy.deepcopy(native_map),
                coordinate_order=dba.ORDER, units=dba.UNITS, source=dict(path=case))
            rows.append(dict(simulation=case, source=case, coordinates=[0.] * 4, residual=[0.] * 4,
                             stability="STABLE", fractional_tunes_xy=self.cof_ref["oriented_fractional_tunes"][:]))
        self.cof_roles["comparison"] = dict(coordinate_order=dba.ORDER, units=dba.UNITS,
                                           rows=rows, same_orbit_within_solver_tolerances=True)
        self.lattice_roles = {}
        old = load(REFERENCES / "historical/dba-lattice-v1.json")
        for role in ("baseline", "matched"):
            machine = load(BASELINE / "dba-lattice/analytic" / (role + "-machine.json"))
            self.lattice_roles[role] = dict(parameters=dict(drift_length_m=old[role]["drift_length_m"],
                quadrupole_g_per_m2=old[role]["g_m2"]), full_tunes=machine["full_tunes"],
                one_turn_map=machine["ring_map_6d"], entrance_periodic_dispersion=machine["periodic_dispersion_m_and_slope"],
                geometry=dict(position_closure_m=machine["position_closure_m"], tangent_closure_norm=0.0))
        raw = load(BASELINE / "dba-lattice/selected-cases/matched/bare-cof.json")
        self.lattice_roles["cof"] = dict(raw, coordinate_order=dba.ORDER, units=dba.UNITS,
                                          opalx_full_tunes=raw["full_tunes"])

    def cof(self):
        return dba_v2.score_cof(Evidence(self.cof_roles), self.cof_ref, self.cases)

    def ring(self):
        return dba_v2.score_lattice(Evidence(self.lattice_roles), self.lattice_ref, None)

    def by_name(self, checks):
        return {c["check"]: c for c in checks}

    def test_six_primary_categories_and_diagnostic_organization(self):
        for checks, diagnostics in (self.cof(), self.ring()):
            self.assertEqual(len(checks), 6)
            self.assertEqual(dba_v2.verdict(checks), "pass")
            self.assertTrue(all(c["measurements"] for c in checks))
            self.assertTrue(all(not d["contributes_to_physics_success"] for d in diagnostics))
        self.assertEqual(self.ring()[1][0]["check"], "periodic_horizontal_dispersion_error")

    def test_dimensionless_coordinates_and_map_similarity_use_fixed_design_scales(self):
        ref = dict(self.cof_ref, characteristic_length_m=2.)
        p = ref["design_p_mc"]
        self.assertEqual(dba_v2.dimensionless([2., p, -4., -2*p], ref), [1., 1., -2., -2.])
        raw = self.cof_roles["nominal_orbit"]["matrix"]
        self.assertLess(dba_v2.map_error(raw, ref)[0], 1e-14)
        modified = copy.deepcopy(raw)
        modified[0][1] += 3e-6 * 2 / p
        self.assertAlmostEqual(dba_v2.map_error(modified, ref)[0], 3e-6)
        self.assertAlmostEqual(dba_v2.closure_error([0., p*1e-8, 0., 0.], ref), 1e-8)

    def test_electron_mechanical_momentum_exceedance_can_pass_in_slope_coordinates(self):
        row = self.cof_roles["comparison"]["rows"][1]
        row["residual"] = [8e-9, 5e-7, 0., 0.]
        row["coordinates"] = [9e-9, 4e-7, 0., 0.]
        checks = self.by_name(self.cof()[0])
        self.assertEqual(checks["closed_orbit_residual"]["verdict"], "pass")
        self.assertEqual(checks["seed_agreement"]["verdict"], "pass")
        self.assertEqual(checks["closed_orbit_residual"]["observed"], 8e-9)

    def test_closure_and_seed_limits_are_strict(self):
        row = self.cof_roles["comparison"]["rows"][1]
        row["residual"][0] = 1e-7
        row["coordinates"][0] = 1e-7
        checks = self.by_name(self.cof()[0])
        for name in ("closed_orbit_residual", "seed_agreement"):
            self.assertEqual(checks[name]["verdict"], "fail")
        row["residual"] = [0., self.cof_ref["design_p_mc"]*2e-7, 0., 0.]
        self.assertEqual(self.by_name(self.cof()[0])["closed_orbit_residual"]["verdict"], "fail")

    def test_incorrect_fractional_branch_fails_without_folding_or_replacement(self):
        row = self.cof_roles["comparison"]["rows"][0]
        row["fractional_tunes_xy"][0] = 1-self.cof_ref["oriented_fractional_tunes"][0]
        check = self.by_name(self.cof()[0])["oriented_fractional_tune_error"]
        self.assertEqual(check["verdict"], "fail")
        self.assertGreater(check["observed"], .5)
        self.assertEqual(check["measurements"][0]["reported_tune"], row["fractional_tunes_xy"][0])

    def test_tune_tolerance_is_inclusive_and_planes_are_independent(self):
        ref = dict(self.cof_ref, oriented_fractional_tunes=[0., 0.])
        self.cof_roles["comparison"]["rows"][0]["fractional_tunes_xy"] = [1e-6, None]
        checks, _ = dba_v2.score_cof(Evidence(self.cof_roles), ref, self.cases)
        detail = self.by_name(checks)["oriented_fractional_tune_error"]["measurements"]
        self.assertEqual(detail[0]["verdict"], "pass")
        self.assertEqual(detail[1]["verdict"], "unscorable")

    def test_unstable_nonconverged_and_wrong_map_remain_failures(self):
        self.cof_roles["comparison"]["rows"][0]["stability"] = "UNSTABLE"
        self.cof_roles["displaced_orbit"]["converged"] = False
        self.cof_roles["displaced_orbit"]["matrix"][0][0] += 1e-4
        checks = self.by_name(self.cof()[0])
        for name in ("cof_convergence", "transverse_stability", "one_turn_matrix_error"):
            self.assertEqual(checks[name]["verdict"], "fail")
        self.assertEqual(checks["closed_orbit_residual"]["observed"], 0.)

    def test_claim_does_not_determine_physics_and_bad_frames_do_not_hide_tunes(self):
        self.cof_roles["comparison"]["same_orbit_within_solver_tolerances"] = False
        self.assertEqual(dba_v2.verdict(self.cof()[0]), "pass")
        self.cof_roles["nominal_orbit"]["units"] = ["m", "slope", "m", "slope"]
        checks = self.by_name(self.cof()[0])
        self.assertEqual(checks["one_turn_matrix_error"]["verdict"], "unscorable")
        self.assertEqual(checks["oriented_fractional_tune_error"]["verdict"], "pass")

    def test_missing_evidence_does_not_hide_known_failures_or_other_errors(self):
        self.cof_roles["displaced_orbit"].pop("matrix")
        self.cof_roles["comparison"]["rows"][0]["residual"][0] = 1e-3
        checks = self.by_name(self.cof()[0])
        self.assertEqual(dba_v2.verdict(list(checks.values())), "fail")
        self.assertAlmostEqual(checks["one_turn_matrix_error"]["observed"], 0., delta=1e-14)
        self.assertFalse(checks["one_turn_matrix_error"]["complete_evidence"])
        self.assertEqual(checks["oriented_fractional_tune_error"]["verdict"], "pass")
        self.cof_roles["comparison"]["rows"][0]["residual"][0] = 0.
        self.assertEqual(dba_v2.verdict(self.cof()[0]), "unscorable")

    def test_duplicate_native_sources_are_not_two_independent_calculations(self):
        rows = self.cof_roles["comparison"]["rows"]
        rows[1]["source"] = rows[0]["source"]
        self.assertEqual(dba_v2.verdict(self.cof()[0]), "unscorable")

    def test_matched_design_need_not_equal_the_independent_optimum(self):
        data = self.lattice_roles["matched"]
        data["parameters"]["drift_length_m"] += 1e-5
        length, strength = dba_v2.model_parameters(data)
        data["full_tunes"], data["entrance_periodic_dispersion"] = lattice.cell_optics(length, strength)
        checks, diagnostics = self.ring()
        self.assertEqual(dba_v2.verdict(checks), "pass")
        self.assertEqual(diagnostics[0]["observed"], 0.)

    def test_inadmissible_and_unstable_parameters_cannot_be_hidden_by_reported_tunes(self):
        data = self.lattice_roles["matched"]
        data["parameters"]["drift_length_m"] = 1.2
        checks = self.by_name(self.ring()[0])
        self.assertEqual(checks["lattice_parameter_validity"]["verdict"], "fail")
        data["parameters"] = dict(drift_length_m=1., quadrupole_g_per_m2=0.)
        check = self.by_name(self.ring()[0])["lattice_parameter_validity"]
        self.assertEqual(check["verdict"], "fail")
        self.assertEqual(check["measurements"][-1]["verdict"], "fail")

    def test_wrong_knobs_with_claimed_matched_tunes_fail_independent_recomputation(self):
        self.lattice_roles["matched"]["parameters"] = dict(drift_length_m=1., quadrupole_g_per_m2=2.84)
        checks = self.by_name(self.ring()[0])
        self.assertEqual(checks["analytical_full_tune_error"]["verdict"], "fail")
        measurements = {m["check"]: m for m in checks["analytical_full_tune_error"]["measurements"]}
        self.assertEqual(measurements["matched_reported_x"]["verdict"], "pass")
        self.assertEqual(measurements["matched_independent_x"]["verdict"], "fail")

    def test_missing_geometry_is_unscorable_and_continuous_tunes_remain_available(self):
        self.lattice_roles["baseline"]["geometry"].pop("tangent_closure_norm")
        checks = self.by_name(self.ring()[0])
        self.assertEqual(checks["geometric_closure"]["verdict"], "unscorable")
        self.assertEqual(checks["opalx_full_tune_error"]["verdict"], "pass")
        self.assertIsNotNone(checks["analytical_full_tune_error"]["observed"])
        self.lattice_roles["matched"]["geometry"]["position_closure_m"] = 2e-7
        self.assertEqual(self.by_name(self.ring()[0])["geometric_closure"]["verdict"], "fail")

    def test_nonsymplectic_map_fails_without_a_direct_reference_map_check(self):
        self.lattice_roles["matched"]["one_turn_map"][0][0] += 1e-3
        checks = self.by_name(self.ring()[0])
        self.assertEqual(checks["symplecticity_residual"]["verdict"], "fail")
        self.assertEqual(checks["analytical_full_tune_error"]["verdict"], "pass")

    def test_lattice_cof_validity_uses_proton_momentum_and_keeps_numeric_residual(self):
        self.lattice_roles["cof"]["residual"] = [0., 1e-8, 0., 0.]
        check = self.by_name(self.ring()[0])["cof_validity"]
        self.assertEqual(check["verdict"], "fail")
        residual = check["measurements"][-1]
        self.assertAlmostEqual(residual["observed"], 1e-8/self.lattice_ref["design_p_mc"])
        self.lattice_roles["cof"]["converged"] = False
        self.lattice_roles["cof"]["stability"] = "UNSTABLE"
        self.assertTrue(all(m["verdict"] == "fail" for m in self.by_name(self.ring()[0])["cof_validity"]["measurements"]))

    def test_full_tune_branch_and_native_evidence_are_required(self):
        self.lattice_roles["cof"]["opalx_full_tunes"] = [.8, .7]
        checks = self.by_name(self.ring()[0])
        self.assertEqual(checks["opalx_full_tune_error"]["verdict"], "fail")
        self.assertAlmostEqual(checks["opalx_full_tune_error"]["measurements"][1]["observed"], -1.)
        self.lattice_roles["cof"].pop("opalx_full_tunes")
        self.assertEqual(self.by_name(self.ring()[0])["opalx_full_tune_error"]["verdict"], "unscorable")
        self.assertEqual(self.by_name(self.ring()[0])["cof_validity"]["verdict"], "pass")
        self.lattice_roles["matched"]["full_tunes"][1] -= 1.
        self.assertEqual(self.by_name(self.ring()[0])["analytical_full_tune_error"]["verdict"], "fail")

    def test_signed_tune_differences_and_diagnostic_dispersion(self):
        self.lattice_roles["cof"]["opalx_full_tunes"] = [.8001, 1.6998]
        for role in ("baseline", "matched"):
            self.lattice_roles[role]["entrance_periodic_dispersion"] = [10000.]
        checks, diagnostics = self.ring()
        self.assertEqual(dba_v2.verdict(checks), "pass")
        native = self.by_name(checks)["opalx_full_tune_error"]["measurements"]
        self.assertAlmostEqual(native[0]["observed"], .0001)
        self.assertAlmostEqual(native[1]["observed"], -.0002)
        self.assertAlmostEqual(native[1]["difference_from_reported_model"], -.0002)
        self.assertGreater(diagnostics[0]["observed"], 9000.)
        self.lattice_roles["matched"].pop("entrance_periodic_dispersion")
        self.assertEqual(dba_v2.verdict(self.ring()[0]), "pass")

    def test_reference_validation_and_cli_fail_precedence(self):
        for ref in (self.cof_ref, self.lattice_ref):
            dba_v2.validate_reference(ref)
            with self.assertRaises(ValueError):
                dba_v2.validate_reference(dict(ref, design_p_mc=0))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = {}
            self.lattice_roles["matched"]["one_turn_map"][0][0] += 1e-3
            self.lattice_roles["baseline"]["geometry"].pop("tangent_closure_norm")
            for role, data in self.lattice_roles.items():
                path = root / (role + ".json")
                path.write_text(json.dumps(data))
                files[role] = path.name
            mapping = root / "artifacts.json"
            mapping.write_text(json.dumps(dict(benchmark="dba-lattice", files=files)))
            report = score(root, mapping, reference_path=REFERENCES / "historical/dba-lattice-v2.json")
            self.assertEqual(report["physics_verdict"], "fail")
            self.assertEqual(report["scoring_revision"], "dba-lattice-physics-v2")
            files.pop("baseline")
            mapping.write_text(json.dumps(dict(benchmark="dba-lattice", files=files)))
            report = score(root, mapping, reference_path=REFERENCES / "historical/dba-lattice-v2.json")
            with contextlib.redirect_stdout(io.StringIO()) as output:
                display(report)
            self.assertIn("unscorable", output.getvalue())

    def test_independent_calibration_report_is_bound_and_preserves_originals(self):
        path = ROOT / "baselines/dba-physics-v2/calibration.json"
        report = load(path)
        self.assertTrue(report["supported"])
        self.assertFalse(report["benchmark_runs_used"])
        self.assertFalse(report["tolerance_fitted"])
        self.assertEqual(len(report["cases"]), 8)
        self.assertEqual(len(report["seed_agreement"]), 3)
        self.assertTrue(all(r["original_pass"] and r["revised_pass"] for r in report["cases"]+report["seed_agreement"]))
        self.assertEqual(report["coordinate_transform_sha256"], hashlib.sha256(Path(dba_v2.__file__).read_bytes()).hexdigest())
        for ref in (self.cof_ref, self.lattice_ref):
            self.assertEqual(ref["closure_validation"]["report_sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        for name, expected in report["source_sha256"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), expected)

    def test_full_precision_reference_values_are_archived_independent_values(self):
        source = load(BASELINE / "dba-cof-1/analytic/tunes.json")
        self.assertEqual(self.cof_ref["oriented_fractional_tunes"], source["oriented_fractional_xy"])
        machine = load(BASELINE / "dba-lattice/analytic/baseline-machine.json")
        self.assertEqual(self.lattice_ref["design_p_mc"], machine["beta0"] * machine["gamma0"])
        self.assertNotIn("matched", self.lattice_ref)
        for obsolete in ("principal_tunes", "closure_position_m", "closure_momentum_mc"):
            self.assertNotIn(obsolete, self.cof_ref)

    def test_all_twenty_published_scores_use_compact_categories(self):
        directory = ROOT / "results/evidence/dba"
        manifest = load(directory / "sources.json")
        comparison = load(directory / "comparison.json")
        self.assertCountEqual(comparison["changed_verdicts"], ["dba-cof-codex-01", "dba-cof-codex-03"])
        self.assertTrue(comparison["resource_metrics_unchanged"])
        self.assertTrue(comparison["fodo_reports_unchanged"])
        self.assertEqual(len(manifest["attempts"]), 20)
        for entry in manifest["attempts"]:
            report = load(ROOT / entry["score"])
            self.assertEqual(len(report["checks"]), 7 if report["benchmark"] == "dba-lattice" else 6)
            self.assertEqual(report["physics_verdict"], "pass")
            self.assertEqual(report["scoring_revision"], "dba-lattice-physics-v4" if report["benchmark"] == "dba-lattice" else dba_v2.REVISIONS[report["benchmark"]])
            self.assertEqual(report["mapping_sha256"], entry["mapping_sha256"])
            self.assertEqual(report["previous_score"]["sha256"], entry["original_score_sha256"])
            self.assertEqual(hashlib.sha256((ROOT / entry["mapping"]).read_bytes()).hexdigest(), entry["mapping_sha256"])
            if report["benchmark"] == "dba-lattice":
                self.assertEqual([d["check"] for d in report["physics_diagnostics"]], ["periodic_horizontal_dispersion_error", "baseline_parameter_consistency", "matched_reported_full_tune_error"])

    def test_geometry_and_matrix_limits_keep_the_prescribed_boundary_conventions(self):
        self.lattice_roles["matched"]["geometry"] = dict(position_closure_m=1e-7, tangent_closure_norm=1e-7)
        self.assertEqual(self.by_name(self.ring()[0])["geometric_closure"]["verdict"], "pass")
        strict = dba_v2.threshold("matrix", "cof", 1e-6, 1e-6, strict=True)
        self.assertEqual(strict["verdict"], "fail")
        self.assertEqual(strict["comparison"], "<")
        # A symplectic map is not directly compared with an independent matrix.
        self.lattice_roles["matched"]["one_turn_map"] = [[int(i == j) for j in range(6)] for i in range(6)]
        self.assertEqual(self.by_name(self.ring()[0])["symplecticity_residual"]["verdict"], "pass")


if __name__ == "__main__":
    unittest.main()
