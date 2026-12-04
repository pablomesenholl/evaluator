import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from evaluator.cli import DEFAULT_REFERENCE, HISTORICAL_REFERENCE, main, score
from evaluator.mapping import BENCHMARK, discover


class MappingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / (BENCHMARK + "-trial")
        self.analysis = "simulations/001-nominal/analysis/001-final"
        self.base = self.root / self.analysis
        (self.base / "data").mkdir(parents=True)
        self.study = self.root / "progress/study.md"
        self.study.parent.mkdir()
        self.study.write_text(f"[Analysis](../{self.analysis}/analysis_summary.md)")
        self.history = self.base / "data/history.csv"
        curve = json.loads(DEFAULT_REFERENCE.read_text())["curve_s_sigma_x_sigma_y_m"]
        with self.history.open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(("s_m", "num_particles", "rms_x_mm", "rms_y_mm", "emit_x_mm_mrad", "emit_y_mm_mrad"))
            writer.writerows((s, 10000, x * 1000, y * 1000, 0.2, 0.3) for s, x, y in curve)
        self.manifest = dict(run_id=self.root.name, simulation_id="001-nominal", status="completed",
                             definition="OPALX-reported normalized RMS emittance and centered transverse RMS sizes",
                             conversions={"emittance_m_to_mm_mrad": 1e6}, data=["data/history.csv"])
        self.write_manifest()
        self.mapping = self.root.parent / "generated.json"

    def write_manifest(self, wrapped=True):
        content = {"data": self.manifest} if wrapped else self.manifest
        (self.base / "manifest.json").write_text(json.dumps(content))

    def run_score(self):
        mapping, _ = discover(self.root)
        self.mapping.write_text(json.dumps(mapping))
        return score(self.root, self.mapping, reference_path=HISTORICAL_REFERENCE)

    def test_generate_score_and_protect_existing_mapping(self):
        args = ["map", "--run", str(self.root), "--output", str(self.mapping)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(args), 0)
            original = self.mapping.read_bytes()
            self.assertEqual(main(args + ["--workflow-status", "failed"]), 2)
            self.assertEqual(self.mapping.read_bytes(), original)
            self.assertEqual(main(args + ["--output", str(self.root / "generated.json")]), 2)
        result = score(self.root, self.mapping, reference_path=HISTORICAL_REFERENCE)
        self.assertEqual(result["physics_verdict"], "pass")
        self.assertEqual(len(result["checks"]), 7)
        self.assertEqual(result["sources"]["statistics"]["columns"]["emit_ny"], "emit_y_mm_mrad")
        self.assertEqual(result["end_to_end"]["status"], "unknown")
        self.assertEqual(result["supplemental_checks"], [])
        with self.assertRaisesRegex(ValueError, "mapping belongs to"):
            score(self.root.with_name(BENCHMARK + "-other"), self.mapping)

    def test_analytic_phase_space_diagnostics(self):
        rows = self.history.read_text().splitlines()
        rows[0] += ",mean_x_mm,xpx,ypy"
        for i in range(1, len(rows)):
            rows[i] += (",-0.5" if i == 1 else ",0") + ",-0.8,1.1"
        self.history.write_text("\n".join(rows))
        result = self.run_score()
        self.assertEqual(result["physics_verdict"], "pass")
        items = {v["check"]: v for v in result["physics_diagnostics"]}
        self.assertAlmostEqual(items["initial_normalized_emittance_x"]["reference"], 0.194991, places=6)
        self.assertAlmostEqual(items["initial_correlation_x"]["difference"], -1.629278, places=6)
        self.assertIn("diagnostic", items["initial_correlation_y"])
        self.assertAlmostEqual(items["peak_centroid_x"]["observed"], 0.5)
        self.assertAlmostEqual(items["peak_centroid_x"]["signed_centroid_m"], -0.0005)
        self.assertIn("diagnostic", items["peak_centroid_y"])

    def test_units_alone_are_insufficient(self):
        self.manifest["definition"] = "geometric RMS emittance"
        self.write_manifest(wrapped=False)
        result = self.run_score()
        self.assertEqual(result["physics_verdict"], "unscorable")
        self.assertEqual(result["checks"][0]["verdict"], "pass")
        self.assertIn("emit_nx", result["checks"][-1]["diagnostic"])

    def test_snapshot_fallback_and_supplemental_verdict(self):
        snap = self.base / "data/snapshot_observables.csv"
        with snap.open("w") as out:
            out.write("s,emit_nx,emit_ny,num_particles\n")
            for i in range(11):
                out.write(f"{i/5},{0.21 if i == 5 else 0.2},0.3,10000\n")
        meta = snap.with_suffix(".metadata.json")
        meta.write_text(json.dumps({"units": {"s": "m", "emit_nx": "mm mrad", "emit_ny": "mm mrad",
                                               "num_particles": "1"}}))
        self.manifest["data"].extend(["data/" + p.name for p in (snap, meta)])
        self.write_manifest()
        result = self.run_score()
        self.assertEqual(result["physics_verdict"], "pass")
        self.assertEqual(result["supplemental_checks"][0]["verdict"], "fail")
        self.manifest.pop("definition")
        self.write_manifest()
        result = self.run_score()
        self.assertEqual(result["physics_verdict"], "fail")
        self.assertEqual(result["checks"][-2]["source_role"], "snapshots")

    def test_no_switch_after_primary_history_fails(self):
        rows = self.history.read_text().splitlines()
        rows[-1] = rows[-1].rsplit(",", 1)[0] + ",0.4"
        self.history.write_text("\n".join(rows))
        result = self.run_score()
        self.assertEqual(result["physics_verdict"], "fail")
        self.assertEqual(result["checks"][-1]["check"], "peak_emittance_drift_y")

    def test_multiple_analyses_and_missing_selected_manifest(self):
        other = self.base.with_name("002-other")
        other.mkdir()
        (other / "manifest.json").write_text("{}")
        self.assertEqual(discover(self.root)[0]["analysis_root"], self.analysis)
        self.study.write_text("")
        with self.assertRaisesRegex(ValueError, "found 2"):
            discover(self.root)
        self.assertEqual(discover(self.root, self.analysis)[0]["analysis_root"], self.analysis)
        self.study.write_text(f"[Analysis](../{self.analysis}-missing/manifest.json)")
        with self.assertRaisesRegex(ValueError, "existing"):
            discover(self.root)

    def test_ambiguous_export_and_manifest_ownership(self):
        another = self.base / "data/statistics.csv"
        another.write_bytes(self.history.read_bytes())
        self.manifest["data"].append("data/statistics.csv")
        self.write_manifest()
        mapped, notes = discover(self.root)
        self.assertNotIn("statistics", mapped["files"])
        self.assertIn("ambiguous", " ".join(notes))
        self.manifest["run_id"] = "another-run"
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "run_id"):
            discover(self.root)
        self.manifest["run_id"] = self.root.name
        self.manifest["data"] = ["../../escape.csv"]
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "escapes"):
            discover(self.root)

    def test_standard_sidecar_must_identify_normalized_emittance_in_both_planes(self):
        csv_path = self.base / "data/renamed.csv"
        csv_path.write_text("s,numParticles,rms_x,rms_y,emit_x,emit_y\n")
        meta_path = csv_path.with_suffix(".csv.metadata.json")
        meta = {"kind": "statistics", "units": {"s": "m", "numParticles": "1", "rms_x": "m", "rms_y": "m",
                                                 "emit_x": "m", "emit_y": "m"},
                "columns": {f"emit_{p}": {"description": "Normalized Emittance " + p} for p in "xy"}}
        self.manifest = {"parent_run_id": self.root.name, "source_simulation_id": "001-nominal",
                         "status": "complete", "data": ["data/" + p.name for p in (csv_path, meta_path)]}
        self.write_manifest(wrapped=False)
        meta_path.write_text(json.dumps(meta))
        mapped, _ = discover(self.root)
        self.assertEqual(mapped["columns"]["statistics"]["emit_nx"], "emit_x")
        meta["columns"]["emit_y"]["description"] = "Geometric Emittance y"
        meta_path.write_text(json.dumps(meta))
        mapped, _ = discover(self.root)
        self.assertNotIn("emit_nx", mapped["columns"]["statistics"])
