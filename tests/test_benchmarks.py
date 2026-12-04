import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluator import dba, lattice, vague
from evaluator.artifacts import Artifacts
from evaluator.cli import DEFAULT_REFERENCE, HISTORICAL_REFERENCE
from evaluator.mapping import discover


class BenchmarkTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ref = json.loads(HISTORICAL_REFERENCE.with_name("dba-lattice-v1.json").read_text())

    def test_lattice_independent_design_and_full_branch(self):
        for role in ("baseline", "matched"):
            spec = self.ref[role]
            tunes, dispersion = lattice.cell_optics(spec["drift_length_m"], spec["g_m2"])
            for actual, expected in zip(tunes, spec["full_tunes"]):
                self.assertAlmostEqual(actual, expected)
            self.assertAlmostEqual(dispersion[0], spec["periodic_dispersion_m_and_slope"][0])
        orbit = dict(converged=True, stability_reported="STABLE", residual=[0]*4,
                     coordinate_order=dba.ORDER, units=dba.UNITS, opalx_full_tunes=[.8, .7])
        path = self.root / "cof.json"
        for value, verdict in (([.8, .7], "fail"), ([.8, 1.7], "pass"), (None, "unscorable")):
            orbit["opalx_full_tunes"] = value
            path.write_text(json.dumps({"data":{"final":orbit}}))
            artifacts = Artifacts(self.root, {"files":{"cof":path.name}})
            checks = lattice.score(artifacts, self.ref, "final")
            self.assertEqual(checks[-1]["verdict"], verdict)
            self.assertTrue(any(c["check"] == "cof_converged" and c["verdict"] == "pass" for c in checks))

    def test_model_cannot_compensate_wrong_knobs_with_claimed_tunes(self):
        path = self.root / "model.json"
        path.write_text(json.dumps({"parameters":{"drift_length_m":1., "quadrupole_g_per_m2":2.84},
                                    "full_tunes":[.8, 1.7]}))
        artifacts = Artifacts(self.root, {"files":{"matched":path.name}})
        by_name = {v["check"]:v for v in lattice.model(artifacts, self.ref, "matched")}
        self.assertEqual(by_name["matched_design_qx"]["verdict"], "fail")
        self.assertEqual(by_name["matched_reported_qx"]["verdict"], "pass")

    def test_vague_derivation_is_independent_of_measured_statistics(self):
        reference = json.loads(HISTORICAL_REFERENCE.read_text())
        reference.update(json.loads(HISTORICAL_REFERENCE.with_name("fodo-vague-v1.json").read_text()))
        path = self.root / "derivation.json"
        path.write_text(json.dumps({"x":{"sigma_p_mc":0.000348922, "rho":-0.829278},
                                    "y":{"sigma_p_mc":0.000423738, "rho":-0.734451}}))
        items = vague.matching(Artifacts(self.root, {"files":{"matching":path.name}}), reference)
        self.assertEqual([v["check"] for v in items if v["verdict"] == "fail"], ["derived_correlation_x"])

    def test_ring_mapping_uses_accepted_simulation_and_scopes_paths(self):
        run = self.root / "dba-lattice-trial"
        base = run / "analysis/final"
        base.mkdir(parents=True)
        path = base / "manifest.json"
        doc = {"products":["cof_verification.json", "baseline.json", "matched.json"],
               "key_results":{"accepted_simulation":"run-b"}}
        path.write_text(json.dumps(doc))
        result, _ = discover(run)
        self.assertEqual(result["cof_simulation"], "run-b")
        self.assertEqual(result["files"]["matched"], "analysis/final/matched.json")
        doc["products"] = ["../../other.json"]
        path.write_text(json.dumps(doc))
        with self.assertRaises(ValueError):
            discover(run)
