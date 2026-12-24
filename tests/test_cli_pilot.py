import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from synthforge.cli import main
from synthforge.pilot import run_pilot


class CLIPilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def call(self, args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def test_cli_generate_validate_score(self):
        bundle = self.root / "bundle"
        code, stdout, _ = self.call(["generate", "--seed", "7", "--output", str(bundle)])
        self.assertEqual(code, 0)
        self.assertIn("task_id", json.loads(stdout))
        code, stdout, _ = self.call(["validate", str(bundle)])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(stdout)["accepted"])
        candidate = self.root / "candidate.sql"
        candidate.write_text("SELECT 1")
        code, stdout, _ = self.call(["score", str(bundle), "--sql-file", str(candidate)])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(stdout)["passed"])

    def test_cli_invalid_config(self):
        bundle = self.root / "bundle"
        code, _, err = self.call(["generate", "--seed", "-1", "--output", str(bundle)])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
        self.assertFalse(bundle.exists())

    def test_cli_schema_export(self):
        code, stdout, _ = self.call(["schema", "public"])
        self.assertEqual(code, 0)
        self.assertIn("properties", json.loads(stdout))

    def test_pilot_report_reproducible_except_duration(self):
        a = run_pilot(self.root / "a", 3)
        b = run_pilot(self.root / "b", 3)
        self.assertTrue(a["all_expected"])
        self.assertEqual(a["counts"], {"validated": 3, "reference_correct": 3,
                                      "control_checks": 18, "control_matches": 18})
        a.pop("elapsed_seconds")
        b.pop("elapsed_seconds")
        self.assertEqual(a, b)

    def test_pilot_refuses_existing_dir(self):
        path = self.root / "exists"
        path.mkdir()
        with self.assertRaises(FileExistsError):
            run_pilot(path, 1)

    def test_pilot_rejects_invalid_count(self):
        with self.assertRaises(ValueError):
            run_pilot(self.root / "pilot", 0)
