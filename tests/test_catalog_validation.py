import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from synthforge.catalog import generate_family
from synthforge.catalog_validation import validate_catalog, load_catalog
from synthforge.contracts import PublicTaskV2, digest_model
from synthforge.suite import run_suite, instruction_overlap

class CatalogValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.bundle=self.root/"task"
        generate_family("software.pagination",42,self.bundle)
    def update(self,path,fn):
        p=self.bundle/path;obj=json.loads(p.read_text());fn(obj);p.write_text(json.dumps(obj))
    def fail(self,name):
        report=validate_catalog(self.bundle)
        self.assertFalse(report.accepted)
        self.assertIn(name,[c.name for c in report.checks if not c.passed])
    def test_tampered_reference_never_executes(self):
        (self.bundle/"private/reference.py").write_text("raise RuntimeError('changed')")
        with patch("synthforge.catalog_validation.score_python") as scorer:
            self.fail("artifact_integrity")
            scorer.assert_not_called()
    def test_rehashed_reference_never_executes(self):
        p=self.bundle/"private/reference.py";p.write_text("def solve(p): return None")
        def edit(o):
            a=next(a for a in o["private_artifacts"] if a["path"]=="reference.py")
            a["sha256"]=hashlib.sha256(p.read_bytes()).hexdigest();a["size_bytes"]=p.stat().st_size
        self.update("private/evaluator.json",edit)
        with patch("synthforge.catalog_validation.score_python") as scorer:
            self.fail("canonical_metadata");scorer.assert_not_called()
    def test_unexpected_public_answer_file_rejected(self):
        (self.bundle/"public/hidden_cases.json").write_text("[]")
        self.fail("artifact_inventory")
    def test_missing_artifact_rejected(self):
        (self.bundle/"public/solution.py").unlink()
        self.fail("artifact_inventory")
    def test_instruction_tamper_and_rehash_rejected(self):
        self.update("public/task.json",lambda o:o.update(instructions="Different task"))
        task=PublicTaskV2.model_validate_json((self.bundle/"public/task.json").read_bytes())
        self.update("private/evaluator.json",lambda o:o.update(public_sha256=digest_model(task)))
        self.fail("canonical_metadata")
    def test_private_seed_tamper_rejected(self):
        self.update("private/evaluator.json",lambda o:o["generation"].update(seed=43))
        self.fail("contract_binding")
    def test_changed_hidden_test_rejected(self):
        (self.bundle/"private/hidden_cases.json").write_text("[]")
        self.fail("artifact_integrity")
    def test_symlink_rejected(self):
        f=self.bundle/"public/solution.py";target=self.root/"target.py";f.rename(target)
        try:f.symlink_to(target)
        except OSError:self.skipTest("symlinks unavailable")
        self.fail("schema_layout")
    def test_duplicate_json_keys_rejected(self):
        p=self.bundle/"public/task.json";s=p.read_text()
        p.write_text(s.replace('"kind": "public_task",','"kind": "public_task", "kind": "public_task",'))
        self.fail("schema_layout")
    def test_no_overwrite(self):
        before=(self.bundle/"public/task.json").read_bytes()
        with self.assertRaises(FileExistsError):generate_family("software.pagination",1,self.bundle)
        self.assertEqual(before,(self.bundle/"public/task.json").read_bytes())
    def test_manifest_duplicate_quarantine(self):
        path=self.root/"suite"
        with patch("synthforge.suite.content_fingerprint",return_value="0"*64):
            report=run_suite(path,("analytics.duplicate_events",),(1,2))
        self.assertFalse(report["all_expected"])
        self.assertEqual(report["counts"]["accepted"],1)
        self.assertEqual(report["counts"]["duplicates"],1)
        self.assertEqual(report["counts"]["quarantined"],1)
        self.assertEqual(len(list((path/"quarantine").iterdir())),1)
        self.assertEqual(len(json.loads((path/"dataset-manifest.json").read_text())["entries"]),1)
    def test_rejected_bundle_quarantined(self):
        from synthforge.catalog_validation import validate_catalog_detailed
        from synthforge.contracts import ReceiptCheck
        from dataclasses import replace
        def defect(p):
            actual=validate_catalog_detailed(p)
            receipt=actual.receipt.model_copy(update={"accepted":False,"checks":actual.receipt.checks+(ReceiptCheck(name="injected_failure",passed=False,detail="test control"),)})
            return replace(actual,receipt=receipt)
        path=self.root/"invalid-suite"
        with patch("synthforge.suite.validate_catalog_detailed",side_effect=defect):
            report=run_suite(path,("analytics.duplicate_events",),(1,))
        self.assertEqual(report["counts"]["quarantined"],1)
        self.assertEqual(report["counts"]["accepted"],0)
        self.assertFalse((path/"dataset-manifest.json").exists())
    def test_lexical_overlap_proxy(self):
        result=instruction_overlap([("a","Return the sorted output"),("b","Return the sorted output"),("c","Something unrelated")])
        self.assertEqual(result["unique_normalized_instruction_templates"],2)
        self.assertEqual(result["identical_instruction_pairs"],1)
        self.assertEqual(result["cross_family_token_jaccard_ge_0_85_pairs"],1)
    def test_duplicate_seeds_rejected_before_output(self):
        path=self.root/"dup"
        with self.assertRaises(ValueError):run_suite(path,("analytics.duplicate_events",),(1,1))
        self.assertFalse(path.exists())
