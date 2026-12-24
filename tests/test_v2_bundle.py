import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from synthforge.contracts import (
    PilotConfiguration, PublicTaskV2, default_pilot_config, digest_model,
)
from synthforge.generator import generate
from synthforge.schema import GenerationConfig, PUBLIC_FILES
from synthforge.v2_bundle import (
    bundle_version, generate_v2, load_v2, migrate_v1, score_v2, validate_v2,
)


class V2BundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bundle = self.root / "bundle"
        self.config = default_pilot_config(GenerationConfig(seed=42))
        generate_v2(self.config, self.bundle)

    def edit(self, relative, fn):
        path = self.bundle / relative
        value = json.loads(path.read_text(encoding="utf-8"))
        fn(value)
        path.write_text(json.dumps(value), encoding="utf-8")

    def fail_check(self, name):
        receipt = validate_v2(self.bundle)
        self.assertFalse(receipt.accepted)
        self.assertIn(name, [c.name for c in receipt.checks if not c.passed])

    def rebind(self):
        public = PublicTaskV2.model_validate_json((self.bundle / "public/task.json").read_bytes())
        self.edit("private/evaluator.json", lambda obj: obj.update(public_sha256=digest_model(public)))

    def test_v2_validates_all_twelve_checks(self):
        report = validate_v2(self.bundle)
        self.assertTrue(report.accepted)
        self.assertEqual(len(report.checks), 12)
        self.assertEqual(bundle_version(self.bundle), "0.2")

    def test_public_document_hides_seed_and_generation(self):
        doc = json.loads((self.bundle / "public/task.json").read_text())
        for key in ("seed", "generation", "config", "dataset", "lineage", "oracle", "rubric"):
            self.assertNotIn(key, doc)
        self.assertEqual(load_v2(self.bundle)[1].generation.seed, 42)

    def test_v2_byte_reproduction(self):
        copy = self.root / "same"
        generate_v2(self.config, copy)
        for file in self.bundle.rglob("*"):
            if file.is_file():
                self.assertEqual(file.read_bytes(), (copy / file.relative_to(self.bundle)).read_bytes())

    def test_v2_no_overwrite(self):
        before = (self.bundle / "public/task.json").read_bytes()
        with self.assertRaises(FileExistsError):
            generate_v2(self.config, self.bundle)
        self.assertEqual(before, (self.bundle / "public/task.json").read_bytes())

    def test_migration_preserves_data_and_source(self):
        old, migrated = self.root / "v1", self.root / "migrated"
        source = generate(self.config.generation, old)
        old_files = {f.relative_to(old): f.read_bytes() for f in old.rglob("*") if f.is_file()}
        converted = migrate_v1(old, migrated)
        direct, _ = load_v2(self.bundle)
        self.assertEqual(converted, direct)
        self.assertNotEqual(converted.task_id, source.task_id)
        self.assertTrue(validate_v2(migrated).accepted)
        for name in PUBLIC_FILES:
            self.assertEqual((old / "public" / name).read_bytes(),
                             (migrated / "public" / name).read_bytes())
        for path, original in old_files.items():
            self.assertEqual((old / path).read_bytes(), original)
        _, private = load_v2(migrated)
        self.assertEqual(private.migration.source_task_id, source.task_id)

    def test_migration_invalid_legacy_refused(self):
        old, new = self.root / "v1", self.root / "migrated"
        generate(self.config.generation, old)
        (old / "public/orders.csv").write_text("invalid")
        with self.assertRaisesRegex(ValueError, "failed validation"):
            migrate_v1(old, new)
        self.assertFalse(new.exists())

    def test_migration_from_current_version_rejected(self):
        with self.assertRaisesRegex(ValueError, "only"):
            migrate_v1(self.bundle, self.root / "new")

    def test_migration_inside_source_rejected(self):
        old = self.root / "v1"
        generate(self.config.generation, old)
        with self.assertRaisesRegex(ValueError, "outside"):
            migrate_v1(old, old / "new")

    def test_dataset_version_is_membership_not_identity(self):
        raw = self.config.model_dump(mode="json")
        raw["dataset_version"] = "0.3.0"
        config = PilotConfiguration.model_validate_json(json.dumps(raw))
        alt = generate_v2(config, self.root / "another")
        task, private = load_v2(self.bundle)
        self.assertEqual(task.task_id, alt.task_id)
        self.assertEqual(load_v2(self.root / "another")[1].dataset.dataset_version, "0.3.0")

    def test_resource_budget_changes_task_identity_and_enforces_rows(self):
        raw = self.config.model_dump(mode="json")
        raw["resource_budget"]["max_result_rows"] = 4
        config = PilotConfiguration.model_validate_json(json.dumps(raw))
        other = self.root / "bounded"
        alternate = generate_v2(config, other)
        self.assertNotEqual(load_v2(self.bundle)[0].task_id, alternate.task_id)
        self.assertTrue(validate_v2(other).accepted)
        task, private = load_v2(other)
        result = score_v2(other, "SELECT region FROM customers LIMIT 5", task, private)
        self.assertEqual(result.reason, "query rejected")
        self.assertTrue(score_v2(other, private.oracle.reference_sql, task, private).passed)

    def test_custom_input_byte_budget_enforced(self):
        raw = self.config.model_dump(mode="json")
        raw["resource_budget"]["max_input_bytes"] = 512
        other = self.root / "short"
        generate_v2(PilotConfiguration.model_validate_json(json.dumps(raw)), other)
        task, private = load_v2(other)
        self.assertTrue(validate_v2(other).accepted)
        self.assertEqual(score_v2(other, "SELECT 1 -- " + "x"*600, task, private).reason,
                         "query rejected")

    def test_private_version_mismatch_rejected(self):
        self.edit("private/evaluator.json", lambda o: o.update(schema_version="0.1"))
        self.fail_check("v2_layout_schema")

    def test_duplicate_json_key_rejected(self):
        p = self.bundle / "public/task.json"
        text = p.read_text()
        p.write_text(text.replace('"kind": "public_task",', '"kind": "public_task", "kind": "public_task",'))
        self.fail_check("v2_layout_schema")

    def test_hidden_answer_role_in_public_rejected(self):
        self.edit("public/task.json", lambda o: o["artifacts"][0].update(role="reference_solution"))
        self.fail_check("v2_layout_schema")

    def test_missing_private_field_rejected(self):
        self.edit("private/evaluator.json", lambda o: o.pop("rubric"))
        self.fail_check("v2_layout_schema")

    def test_digest_tampering_rejected(self):
        self.edit("public/task.json", lambda o: o.update(instructions="Different task"))
        self.fail_check("v2_pair_binding")

    def test_rehashed_public_metadata_still_rejected(self):
        self.edit("public/task.json", lambda o: o.update(instructions="Different task"))
        self.rebind()
        self.fail_check("v2_pilot_contract")

    def test_rehashed_artifact_still_rejected_by_seed(self):
        path = self.bundle / "public/orders.csv"
        with path.open("a") as f:
            f.write("999,1,2025-01-01,paid,1\n")
        content = path.read_bytes()
        def change(o):
            record = next(a for a in o["artifacts"] if a["path"] == "orders.csv")
            record.update(sha256=hashlib.sha256(content).hexdigest(), size_bytes=len(content))
        self.edit("public/task.json", change)
        self.rebind()
        self.fail_check("seed_reproducibility")

    def test_corrupt_artifact_rejected(self):
        with (self.bundle / "public/orders.csv").open("a") as f:
            f.write("corrupt\n")
        self.fail_check("artifact_integrity")

    def test_seed_change_rejected_by_identity(self):
        self.edit("private/evaluator.json", lambda o: o["generation"].update(seed=43))
        self.fail_check("v2_pair_binding")

    def test_wrong_ground_truth_rejected(self):
        def alter(o):
            o["oracle"]["rows"][0][1] += 1
        self.edit("private/evaluator.json", alter)
        self.fail_check("independent_oracle")

    def test_wrong_reference_rejected(self):
        self.edit("private/evaluator.json", lambda o: o["oracle"].update(reference_sql="SELECT 1"))
        self.fail_check("reference_correctness")

    def test_fabricated_pilot_quality_result_rejected(self):
        self.edit("private/evaluator.json", lambda o: o["quality_metrics"][0].update(
            status="measured", value=1.0, unit="fraction", evidence_ref="fake"))
        self.fail_check("v2_pilot_contract")
