"""Public archive integrity, safe restoration and session-only native evidence."""

import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from evaluator.capture import minimax
from results import archive_benchmarks as archive


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.patcher = patch.object(archive, "DATA", self.root)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def record(self, name="output/run/data.csv", content=b"s,x\n0,1\n"):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as tar:
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), 0o644
            tar.addfile(info, io.BytesIO(content))
        data = stream.getvalue()
        parts = []
        for index, offset in enumerate(range(0, len(data), 57)):
            path = self.root / f"chunk{index}"
            block = data[offset:offset+57]
            path.write_bytes(block)
            parts.append(dict(path=path.name, size=len(block), sha256=archive.sha(path)))
        return dict(cohort="cohort", attempt_id="attempt", parts=parts,
                    files=[dict(path=name, size=len(content), sha256=hashlib.sha256(content).hexdigest())])

    def test_verify_restore_and_preserve_existing_files(self):
        record = self.record()
        target = self.root / "cohort/benchmark-runs/attempt/output/run/data.csv"
        archive.process(record, False)
        self.assertFalse(target.exists())
        archive.process(record, True)
        self.assertEqual(target.read_bytes(), b"s,x\n0,1\n")
        archive.process(record, True)
        target.write_text("operator changes")
        with self.assertRaisesRegex(ValueError, "Existing file differs"):
            archive.process(record, True)
        self.assertEqual(target.read_text(), "operator changes")

    def test_corruption_and_path_traversal_are_rejected(self):
        record = self.record()
        (self.root / record["parts"][0]["path"]).write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "Corrupt archive part"):
            archive.process(record, False)
        record = self.record("../../escape")
        with self.assertRaisesRegex(ValueError, "Unsafe archive path"):
            archive.process(record, True)
        self.assertFalse((self.root / "escape").exists())

    def test_member_hash_and_inventory_are_verified(self):
        record = self.record()
        record["files"][0]["sha256"] = "incorrect"
        with self.assertRaisesRegex(ValueError, "Archive checksum mismatch"):
            archive.process(record, False)
        record["files"] = []
        with self.assertRaisesRegex(ValueError, "Unexpected archive member"):
            archive.process(record, False)

    def test_minimax_export_contains_only_selected_session_tables(self):
        attempt = self.root / "attempt"
        source = attempt / "home/.minimax/v2/sqlite/runtime-state.sqlite"
        source.parent.mkdir(parents=True)
        with sqlite3.connect(source) as db:
            db.execute("CREATE TABLE local_runtime_message_rows(id INTEGER, session_id TEXT, role TEXT, created_at_ms INTEGER, data_json TEXT)")
            db.execute("CREATE TABLE local_runtime_token_usage(id INTEGER, session_id TEXT, model TEXT, input_tokens INTEGER, output_tokens INTEGER, reasoning_tokens INTEGER, cache_read_tokens INTEGER, cache_write_tokens INTEGER)")
            db.execute("CREATE TABLE private_account_data(password TEXT)")
            db.execute("INSERT INTO private_account_data VALUES ('must not be exported')")
            for ident, session in enumerate(("selected", "unrelated")):
                db.executemany("INSERT INTO local_runtime_message_rows VALUES (?,?,?,?,?)", [
                    (2*ident+1, session, "user", 1000, '{}'),
                    (2*ident+2, session, "assistant", 4000, '{"tool_calls":[]}')])
                db.execute("INSERT INTO local_runtime_token_usage VALUES (?,?,?,?,?,?,?,?)",
                           (ident, session, "model", 100, 20, 0, 50, 0))
        (attempt / "usage.json").write_text(json.dumps(minimax(source, "selected")))
        destination = self.root / "native"
        destination.mkdir()
        exported = archive.native_export(attempt, "minimax", "selected", destination)
        with sqlite3.connect(exported) as db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertEqual(tables, {"local_runtime_message_rows", "local_runtime_token_usage"})
            self.assertEqual(db.execute("SELECT DISTINCT session_id FROM local_runtime_message_rows").fetchall(), [("selected",)])
        self.assertEqual(minimax(exported, "selected"), minimax(source, "selected"))

    def test_secret_detection_does_not_print_value(self):
        path = self.root / "log.txt"
        secret = b"private-credential-used-for-unit-test"
        path.write_bytes(b"header " + secret)
        with self.assertRaisesRegex(ValueError, "value withheld") as context:
            archive.check_secrets(path, {secret})
        self.assertNotIn(secret.decode(), str(context.exception))


if __name__ == "__main__":
    unittest.main()
