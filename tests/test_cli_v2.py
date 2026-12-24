import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from synthforge.cli import main
from synthforge.compatibility import run_compatibility
from synthforge.contracts import DatasetManifest, ValidationReceipt, default_pilot_config
from synthforge.pilot import run_pilot
from synthforge.schema import GenerationConfig
from synthforge.v2_bundle import bundle_version


class V2CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def call(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def generate(self, directory, version=None):
        args = ["generate", "--seed", "42", "--output", str(directory)]
        if version:
            args += ["--schema-version", version]
        code, stdout, _ = self.call(args)
        self.assertEqual(code, 0)
        return json.loads(stdout)

    def test_default_current_legacy_opt_in(self):
        self.assertEqual(self.generate(self.root / "v2")["schema_version"], "0.2")
        self.assertEqual(self.generate(self.root / "v1", "0.1")["schema_version"], "0.1")
        self.assertEqual(self.call(["validate", str(self.root / "v1")])[0], 0)

    def test_config_generation(self):
        config = self.root / "config.json"
        config.write_text(default_pilot_config(GenerationConfig(seed=9)).model_dump_json())
        bundle = self.root / "task"
        code, _, _ = self.call(["generate", "--config", str(config), "--output", str(bundle)])
        self.assertEqual(code, 0)
        self.assertEqual(bundle_version(bundle), "0.2")

    def test_config_conflicting_flags_rejected(self):
        config = self.root / "config.json"
        config.write_text(default_pilot_config(GenerationConfig(seed=9)).model_dump_json())
        code, _, _ = self.call(["generate", "--config", str(config), "--seed", "1",
                                "--output", str(self.root / "task")])
        self.assertEqual(code, 2)

    def test_missing_seed_rejected(self):
        code, _, _ = self.call(["generate", "--output", str(self.root / "missing")])
        self.assertEqual(code, 2)

    def test_schema_exports(self):
        for kind in ("public", "private", "config", "receipt", "dataset"):
            with self.subTest(kind=kind):
                code, out, _ = self.call(["schema", kind])
                self.assertEqual(code, 0)
                self.assertEqual(json.loads(out)["properties"]["schema_version"]["const"], "0.2")
        code, out, _ = self.call(["schema", "public", "--schema-version", "0.1"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["properties"]["schema_version"]["const"], "0.1")

    def test_save_receipt_exclusive(self):
        bundle = self.root / "task"
        self.generate(bundle)
        path = self.root / "receipt.json"
        code, _, _ = self.call(["validate", str(bundle), "--report", str(path)])
        self.assertEqual(code, 0)
        self.assertTrue(ValidationReceipt.model_validate_json(path.read_bytes()).accepted)
        before = path.read_bytes()
        self.assertEqual(self.call(["validate", str(bundle), "--report", str(path)])[0], 2)
        self.assertEqual(path.read_bytes(), before)

    def test_report_inside_bundle_rejected(self):
        bundle = self.root / "task"
        self.generate(bundle)
        path = bundle / "public/report.json"
        self.assertEqual(self.call(["validate", str(bundle), "--report", str(path)])[0], 2)
        self.assertFalse(path.exists())

    def test_v2_reference_scores_and_wrong_query_fails(self):
        bundle = self.root / "task"
        self.generate(bundle)
        oracle = json.loads((bundle / "private/evaluator.json").read_text())
        q = self.root / "query.sql"
        q.write_text(oracle["oracle"]["reference_sql"])
        self.assertEqual(self.call(["score", str(bundle), "--sql-file", str(q)])[0], 0)
        q.write_text("SELECT 1")
        self.assertEqual(self.call(["score", str(bundle), "--sql-file", str(q)])[0], 1)

    def test_cli_migrate(self):
        source, migrated = self.root / "old", self.root / "migrated"
        self.generate(source, "0.1")
        code, out, _ = self.call(["migrate", str(source), "--output", str(migrated)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["schema_version"], "0.2")
        self.assertEqual(self.call(["validate", str(migrated)])[0], 0)

    def test_unknown_bundle_version_fails_closed(self):
        bundle = self.root / "task"
        self.generate(bundle)
        path = bundle / "public/task.json"
        obj = json.loads(path.read_text())
        obj["schema_version"] = "7.0"
        path.write_text(json.dumps(obj))
        code, out, _ = self.call(["validate", str(bundle)])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["accepted"])

    def test_pilot_writes_manifest_and_receipts(self):
        out = self.root / "pilot"
        report = run_pilot(out, 3, schema_version="0.2")
        self.assertTrue(report["all_expected"])
        self.assertEqual(report["counts"]["control_matches"], 18)
        manifest = DatasetManifest.model_validate_json((out / "dataset-manifest.json").read_bytes())
        self.assertEqual(len(manifest.entries), 3)
        for path in (out / "validation-receipts").glob("*.json"):
            self.assertTrue(ValidationReceipt.model_validate_json(path.read_bytes()).accepted)
        self.assertEqual(self.call(["validate-manifest", str(out / "dataset-manifest.json")])[0], 0)

    def test_compatibility_parity_reproducible(self):
        a = run_compatibility(self.root / "a", 3)
        b = run_compatibility(self.root / "b", 3)
        self.assertTrue(a["all_expected"])
        self.assertEqual(a["counts"]["query_matches"], 21)
        self.assertEqual(a["counts"]["artifact_parity"], 3)
        a.pop("elapsed_seconds")
        b.pop("elapsed_seconds")
        self.assertEqual(a, b)
