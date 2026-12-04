"""Reviewed analytical evidence: provenance, preservation and complete-cell mapping."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
if HAS_NUMPY:
    import numpy as np
    from results.fodo_evidence import export_curve, math_definitions, save_bytes, sha
    from evaluator.artifacts import Artifacts
    from evaluator import fodo


@unittest.skipUnless(HAS_NUMPY, "Optional analytical extraction tests require NumPy")
class FodoEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_declarations_exclude_imports_main_and_analysis_side_effects(self):
        path = self.root / "agent.py"
        path.write_text("import unavailable_dependency\nSCALE = 2\n"
                        "def envelope(s):\n    return SCALE * s\n"
                        "raise RuntimeError('analysis body must not execute')\n"
                        "if __name__ == '__main__':\n    raise RuntimeError('main')\n")
        module = math_definitions(path, 2)
        self.assertEqual(module.envelope(3), 6)

    def test_existing_evidence_is_verified_and_never_overwritten(self):
        path = self.root / "evidence.csv"
        save_bytes(path, b"original\n")
        save_bytes(path, b"original\n")
        with self.assertRaisesRegex(ValueError, "Different evidence"):
            save_bytes(path, b"different\n")
        self.assertEqual(path.read_bytes(), b"original\n")

    def fixture(self):
        run = self.root / "run"
        run.mkdir()
        (run / "old.csv").write_text("s,x,y\n0.01,0.001,0.001\n1.99,0.001,0.001\n")
        mapping = dict(files={"analytic_curve": "old.csv"},
                       columns={"analytic_curve": dict(s="s", rms_x="x", rms_y="y")},
                       units={"analytic_curve": dict(s="m", x="m", y="m")})
        path = self.root / "mapping.json"
        path.write_text(json.dumps(mapping))
        source = run / "model.json"
        source.write_text('{"source": "agent"}')
        reviewed = dict(original_mapping_sha256=sha(path), original_curve_sha256=sha(run / "old.csv"),
                        source_sha256={"model.json": sha(source)})
        output = self.root / "review"
        output.mkdir()
        (output / "reviewed-sources.json").write_text(json.dumps(reviewed))
        arrays = {p: (np.array([0., 1., 2.]), np.array([.001, .001, .001])) for p in "xy"}
        return run, path, reviewed, output, arrays

    def test_hash_change_aborts_before_any_agent_definition_is_evaluated(self):
        run, mapping, reviewed, directory, arrays = self.fixture()
        (run / "model.json").write_text('{"changed": true}')
        with patch("results.fodo_evidence.archived_model") as model:
            with self.assertRaisesRegex(ValueError, "source changed"):
                export_curve(run, mapping, "test", reviewed, directory)
            model.assert_not_called()
        self.assertFalse((directory / "exports").exists())

    def test_export_mapping_reads_completed_evidence_without_changing_original(self):
        run, mapping, reviewed, directory, arrays = self.fixture()
        # Dense sampling is required even for the trivial fixture envelope.
        arrays = {p: (np.linspace(0, 2, 101), np.full(101, .001)) for p in "xy"}
        original = (mapping.read_bytes(), (run / "old.csv").read_bytes())
        with patch("results.fodo_evidence.archived_model", return_value=(None, arrays, "existing agent JSON")):
            revised, meta = export_curve(run, mapping, "test", reviewed, directory)
            self.assertEqual(export_curve(run, mapping, "test", reviewed, directory)[0], revised)
        artifact = Artifacts(run, json.loads(revised.read_text()))
        table = artifact.table("analytic_curve", {k: fodo.LENGTH for k in ("s", "rms_x", "rms_y")})
        self.assertEqual((table["s"][0], table["s"][-1]), (0, 2))
        self.assertIn("analytic_curve_metadata", artifact.sources)
        self.assertFalse(meta["independent_reference_used_for_extraction"])
        self.assertEqual(meta["source_sha256"], reviewed["source_sha256"])
        self.assertEqual((mapping.read_bytes(), (run / "old.csv").read_bytes()), original)

    def test_inconsistent_agent_export_is_rejected(self):
        run, mapping, reviewed, directory, arrays = self.fixture()
        wrong = lambda s, p: np.full(len(s), .0011)
        with patch("results.fodo_evidence.archived_model", return_value=(wrong, None, "changed model")):
            with self.assertRaisesRegex(ValueError, "differs from prior"):
                export_curve(run, mapping, "test", reviewed, directory)
        self.assertFalse((directory / "exports").exists())


if __name__ == "__main__":
    unittest.main()
