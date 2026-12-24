import json
import tempfile
import unittest
from pathlib import Path

from synthforge.generator import generate, manifest_entry
from synthforge.schema import GenerationConfig
from synthforge.validation import validate


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bundle = Path(self.temp.name) / "task"
        generate(GenerationConfig(seed=42), self.bundle)

    def rewrite(self, relative, fn):
        path = self.bundle / relative
        obj = json.loads(path.read_text())
        fn(obj)
        path.write_text(json.dumps(obj))

    def failed(self, name):
        report = validate(self.bundle)
        self.assertFalse(report.accepted)
        self.assertIn(name, [c.name for c in report.checks if not c.passed])

    def test_valid_bundle(self):
        report = validate(self.bundle)
        self.assertTrue(report.accepted)
        self.assertEqual(len(report.checks), 9)

    def test_missing_evaluator_rejected(self):
        (self.bundle / "private/evaluator.json").unlink()
        self.failed("layout_and_schema")

    def test_hidden_file_in_public_rejected(self):
        (self.bundle / "public/answers.json").write_text("{}")
        self.failed("layout_and_schema")

    def test_leaked_answer_field_rejected(self):
        self.rewrite("public/task.json", lambda obj: obj.update(reference_sql="SELECT 1"))
        self.failed("layout_and_schema")

    def test_unknown_private_field_rejected(self):
        self.rewrite("private/evaluator.json", lambda obj: obj.update(extra="x"))
        self.failed("layout_and_schema")

    def test_wrong_task_id_rejected(self):
        self.rewrite("private/evaluator.json", lambda obj: obj.update(task_id="sf-" + "0" * 24))
        self.failed("identity")

    def test_corrupted_csv_rejected(self):
        with (self.bundle / "public/orders.csv").open("a") as handle:
            handle.write("999,1,2025-01-01,paid,1\n")
        self.failed("artifact_integrity")

    def test_tampered_csv_with_updated_hash_rejected(self):
        p = self.bundle / "public/orders.csv"
        with p.open("a") as handle:
            handle.write("999,1,2025-01-01,paid,1\n")
        entry = manifest_entry(p).model_dump()
        def update(obj):
            obj["artifacts"] = [entry if e["name"] == p.name else e for e in obj["artifacts"]]
        self.rewrite("public/task.json", update)
        self.failed("seed_reproducibility")

    def test_wrong_oracle_rejected(self):
        def change(obj):
            obj["expected_rows"][0]["revenue_cents"] += 1
        self.rewrite("private/evaluator.json", change)
        self.failed("independent_oracle")

    def test_wrong_reference_rejected(self):
        self.rewrite("private/evaluator.json", lambda obj: obj.update(reference_sql="SELECT 1"))
        self.failed("reference_correctness")

    def test_restricted_reference_rejected(self):
        self.rewrite("private/evaluator.json", lambda obj: obj.update(reference_sql="DROP TABLE orders"))
        self.failed("reference_correctness")

    def test_changed_instructions_rejected(self):
        self.rewrite("public/task.json", lambda obj: obj.update(instructions="Find anything."))
        self.failed("instruction_contract")

    def test_duplicate_manifest_entry_rejected(self):
        def change(obj):
            obj["artifacts"][1] = obj["artifacts"][0]
        self.rewrite("public/task.json", change)
        self.failed("artifact_integrity")

    def test_corrupt_database_rejected(self):
        (self.bundle / "public/database.sqlite").write_bytes(b"not a database")
        self.failed("database_consistency")

    def test_database_change_with_updated_hash_rejected(self):
        import sqlite3
        p = self.bundle / "public/database.sqlite"
        con = sqlite3.connect(p)
        try:
            con.execute("UPDATE orders SET amount_cents=amount_cents+1 WHERE order_id=1")
            con.commit()
        finally:
            con.close()
        entry = manifest_entry(p).model_dump()
        def update(obj):
            obj["artifacts"] = [entry if e["name"] == p.name else e for e in obj["artifacts"]]
        self.rewrite("public/task.json", update)
        self.failed("database_consistency")

    def test_symlink_rejected(self):
        link = self.bundle / "public/orders.csv"
        external = self.bundle.parent / "external.csv"
        link.rename(external)
        try:
            link.symlink_to(external)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.failed("layout_and_schema")
