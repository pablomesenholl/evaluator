import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest

from evaluator.cli import DEFAULT_REFERENCE, HISTORICAL_REFERENCE, main


class ScoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "archive" / "final analysis"
        self.data.mkdir(parents=True)
        self.mapping = self.root / "mapping.json"
        self.files = {"statistics": "sizes.csv", "statistics_metadata": "sizes.json",
                      "snapshots": "particles.csv", "snapshots_metadata": "particles.json"}
        self.mapping.write_text(json.dumps({
            "analysis_root": "final analysis", "files": self.files,
            "columns": {"statistics": {"rms_x": "width_x_mm"}}
        }))
        ref = json.loads(DEFAULT_REFERENCE.read_text())
        self.sizes = [[s, x * 1000, y, 10000] for s, x, y in ref["curve_s_sigma_x_sigma_y_m"]]
        self.snapshots = [[i / 5, 0.20, 0.28, 10000, "success"] for i in range(11)]
        self.headers = {"statistics": ["s", "width_x_mm", "rms_y", "numParticles"],
                        "snapshots": ["s", "emit_nx", "emit_ny", "num_particles", "status"]}
        self.write_table("statistics", self.sizes)
        self.write_table("snapshots", self.snapshots)
        self.units("statistics", ["m", "mm", "m", "1"])
        self.units("snapshots", ["m", "mm mrad", "mm mrad", "1"])

    def write_table(self, role, rows):
        with (self.data / self.files[role]).open("w", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(self.headers[role])
            writer.writerows(rows)

    def units(self, role, units):
        (self.data / self.files[role + "_metadata"]).write_text(json.dumps(
            {"units": dict(zip(self.headers[role], units))}))

    def score(self, expected):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["score", "--run", str(self.data.parent),
                         "--artifacts", str(self.mapping), "--reference", str(HISTORICAL_REFERENCE), "--json"])
        report = json.loads(buf.getvalue())
        self.assertEqual(code, expected, report)
        return report, buf.getvalue()

    def test_exact_curve_renamed_column_units_and_reproducibility(self):
        report, first = self.score(0)
        self.assertEqual(first, self.score(0)[1])
        self.assertEqual(len(report["checks"]), 7)
        self.assertEqual(report["delivery"]["manifest"]["status"], "unmapped")

    def test_bad_curve_exit_and_emittance(self):
        for row in self.sizes:
            row[1] *= 1.1
        self.snapshots[5][2] *= 1.1
        self.write_table("statistics", self.sizes)
        self.write_table("snapshots", self.snapshots)
        report, _ = self.score(1)
        failures = [r["check"] for r in report["checks"] if r["verdict"] == "fail"]
        self.assertCountEqual(failures, ["envelope_curve_x", "exit_size_x", "peak_emittance_drift_y"])

    def test_missing_snapshots_preserves_envelope_results(self):
        (self.data / self.files["snapshots"]).unlink()
        report, _ = self.score(2)
        self.assertEqual(report["checks"][0]["verdict"], "pass")
        self.assertIn("particles.csv", report["checks"][-1]["diagnostic"])

    def test_sampling_gaps_and_truncated_run(self):
        self.write_table("statistics", self.sizes[:-50])
        self.write_table("snapshots", self.snapshots[:4] + self.snapshots[5:])
        report, _ = self.score(2)
        self.assertEqual(report["checks"][0]["verdict"], "fail")
        self.assertIn("coverage", report["checks"][1]["diagnostic"])
        self.assertIn("gap", report["checks"][-1]["diagnostic"])

    def test_unknown_unit_and_nonnumeric_value(self):
        self.units("statistics", ["m", "unknown", "m", "1"])
        self.snapshots[2][1] = "NaN"
        self.write_table("snapshots", self.snapshots)
        report, _ = self.score(2)
        self.assertIn("unknown", report["checks"][0]["diagnostic"])
        self.assertIn("line 4", report["checks"][-1]["diagnostic"])

    def test_failed_snapshot_and_wrong_population(self):
        self.snapshots[1][-1] = "partial"
        self.sizes[20][-1] = 9999
        self.write_table("statistics", self.sizes)
        self.write_table("snapshots", self.snapshots)
        report, _ = self.score(2)
        self.assertIn("particles", report["checks"][1]["diagnostic"])
        self.assertIn("partial", report["checks"][-1]["diagnostic"])
