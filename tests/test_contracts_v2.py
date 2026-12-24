"""Schema and cross-document invariants, independent from generation execution."""
import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from synthforge.contracts import (
    ArtifactOracle, DatasetEntry, DatasetManifest, Difficulty, Lineage, MutationRecord, PilotConfiguration,
    PrivateEvaluatorV2, PublicArtifact, PublicTaskV2, QualityMetric, ResourceBudget,
    ScoringRubric, SqlOracle, ValidationReceipt, default_pilot_config, digest_model,
    compute_task_id, validate_pair,
)
from synthforge.schema import GenerationConfig
from synthforge.v2_bundle import generate_v2, load_v2, validate_v2


def updated(model, **changes):
    data = model.model_dump(mode="json")
    data.update(changes)
    return type(model).model_validate_json(json.dumps(data))


class V2ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bundle = Path(self.temp.name) / "task"
        generate_v2(default_pilot_config(GenerationConfig(seed=42)), self.bundle)
        self.task, self.private = load_v2(self.bundle)

    def test_explicit_version_required(self):
        payload = self.task.model_dump(mode="json")
        payload.pop("schema_version")
        with self.assertRaises(ValidationError):
            PublicTaskV2.model_validate_json(json.dumps(payload))

    def test_unknown_version_rejected(self):
        with self.assertRaises(ValidationError):
            updated(self.task, schema_version="9.0")

    def test_schema_discriminators(self):
        with self.assertRaises(ValidationError):
            updated(self.task, kind="private_evaluator")
        with self.assertRaises(ValidationError):
            updated(self.private, kind="public_task")

    def test_public_contract_no_private_schema_fields(self):
        schema = json.dumps(PublicTaskV2.model_json_schema())
        for forbidden in ("reference_sql", "hidden_tests", "seed", "expected_rows",
                          "generation", "oracle", "rubric", "lineage", "dataset"):
            with self.subTest(field=forbidden):
                self.assertNotIn('"' + forbidden + '"', schema)

    def test_public_rejects_private_fields(self):
        for key, value in (("seed", 42), ("oracle", {}), ("hidden_tests", []),
                           ("reference_sql", "SELECT 1"), ("generation", {})):
            with self.subTest(field=key), self.assertRaises(ValidationError):
                updated(self.task, **{key: value})

    def test_invalid_domain_rejected(self):
        with self.assertRaises(ValidationError):
            updated(self.task, domain="unknown")

    def test_artifact_paths_reject_traversal_and_devices(self):
        artifact = self.task.artifacts[0]
        for path in ("/tmp/out", "../private/answer", "dir/../answer", "a\\b", "C:/file",
                     "x//y", "x/./y", "NUL.txt", "dir/COM1", ".hidden", "x.", "task.json",
                     "private/evaluator.json"):
            with self.subTest(path=path), self.assertRaises(ValidationError):
                updated(artifact, path=path)

    def test_artifact_hash_strict(self):
        with self.assertRaises(ValidationError):
            updated(self.task.artifacts[0], sha256="bad")

    def test_artifact_role_private_rejected(self):
        with self.assertRaises(ValidationError):
            updated(self.task.artifacts[0], role="hidden_test")

    def test_casefold_duplicate_artifacts_rejected(self):
        first = self.task.artifacts[0].model_dump(mode="json")
        alternate = dict(first, path=first["path"].upper())
        with self.assertRaises(ValidationError):
            updated(self.task, artifacts=[first, alternate])

    def test_environment_must_reference_artifact(self):
        with self.assertRaises(ValidationError):
            updated(self.task, initial_environment=["missing.sqlite"])

    def test_public_test_role_required(self):
        with self.assertRaises(ValidationError):
            updated(self.task, public_tests=["orders.csv"])

    def test_output_columns_required_for_sql(self):
        with self.assertRaises(ValidationError):
            updated(self.task.expected_output, columns=[])

    def test_duplicate_columns_rejected(self):
        col = self.task.expected_output.columns[0].model_dump(mode="json")
        with self.assertRaises(ValidationError):
            updated(self.task.expected_output, columns=[col, col])

    def test_non_sql_columns_rejected(self):
        with self.assertRaises(ValidationError):
            updated(self.task.expected_output, kind="file_state")

    def test_empirical_difficulty_requires_evidence(self):
        with self.assertRaises(ValidationError):
            Difficulty(level=3, calibration="empirical", evidence_ref=None)

    def test_heuristic_difficulty_cannot_claim_evidence(self):
        with self.assertRaises(ValidationError):
            Difficulty(level=2, calibration="heuristic", evidence_ref="unverified")

    def test_difficulty_out_of_range(self):
        with self.assertRaises(ValidationError):
            Difficulty(level=6, calibration="heuristic", evidence_ref=None)

    def test_rubric_points_bounds(self):
        with self.assertRaises(ValidationError):
            updated(self.private.rubric, passing_points=2)

    def test_rubric_duplicate_criteria(self):
        item = self.private.rubric.criteria[0].model_dump(mode="json")
        with self.assertRaises(ValidationError):
            updated(self.private.rubric, criteria=[item, item], passing_points=2)

    def test_all_or_nothing_requires_all_points(self):
        criterion = self.private.rubric.criteria[0].model_dump(mode="json")
        criterion["points"] = 2
        with self.assertRaises(ValidationError):
            updated(self.private.rubric, criteria=[criterion], passing_points=1)

    def test_mutation_lineage_requires_parent_records(self):
        parent = "sf2-" + "1" * 24
        with self.assertRaises(ValidationError):
            Lineage(parent_task_ids=(parent,), mutations=())

    def test_mutation_records_cannot_reference_unknown_parent(self):
        mutation = MutationRecord(parent_task_id="sf2-" + "1"*24, operator="noise",
                                  operator_version="1.0", parameters={})
        with self.assertRaises(ValidationError):
            Lineage(parent_task_ids=(), mutations=(mutation,))

    def test_mutated_generation_requires_parents(self):
        gen = self.private.generation.model_dump(mode="json")
        gen["method"] = "mutation"
        with self.assertRaises(ValidationError):
            updated(self.private, generation=gen)

    def test_self_parent_rejected(self):
        gen = self.private.generation.model_dump(mode="json")
        gen["method"] = "mutation"
        mutation = {"parent_task_id": self.private.task_id, "operator": "noise",
                    "operator_version": "1.0", "parameters": {}}
        with self.assertRaises(ValidationError):
            updated(self.private, generation=gen,
                    lineage={"parent_task_ids": [self.private.task_id], "mutations": [mutation]})

    def test_valid_lineage_contract(self):
        parent = "sf2-" + "1"*24
        mutation = MutationRecord(parent_task_id=parent, operator="variation",
                                  operator_version="1.0", parameters={"count": 2})
        self.assertEqual(Lineage(parent_task_ids=(parent,), mutations=(mutation,)).mutations[0], mutation)

    def test_invalid_hidden_reference(self):
        with self.assertRaises(ValidationError):
            updated(self.private, hidden_tests=["tests/secret.py"])

    def test_sql_oracle_row_width(self):
        with self.assertRaises(ValidationError):
            updated(self.private.oracle, rows=[["East"]])

    def test_sql_oracle_nested_cell_rejected(self):
        with self.assertRaises(ValidationError):
            updated(self.private.oracle, rows=[["East", {"amount": 1}]])

    def test_unmeasured_quality_cannot_claim_value(self):
        with self.assertRaises(ValidationError):
            QualityMetric(name="learnability", status="unmeasured", value=1.0,
                          unit="percent", evidence_ref=None)

    def test_measured_quality_requires_evidence(self):
        with self.assertRaises(ValidationError):
            QualityMetric(name="realism", status="measured", value=1.0,
                          unit="fraction", evidence_ref=None)

    def test_duplicate_quality_metrics(self):
        metric = self.private.quality_metrics[0].model_dump(mode="json")
        with self.assertRaises(ValidationError):
            updated(self.private, quality_metrics=[metric, metric])

    def test_budget_rejects_noninteger_and_zero(self):
        for value in (0, "100", True):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                updated(self.task.resource_budget, wall_time_ms=value)

    def test_pilot_rejects_unsupported_memory_budget(self):
        cfg = default_pilot_config(GenerationConfig(seed=1))
        budget = cfg.resource_budget.model_dump(mode="json")
        budget["max_memory_mib"] = 128
        with self.assertRaises(ValidationError):
            updated(cfg, resource_budget=budget)

    def test_pair_id_binding(self):
        with self.assertRaisesRegex(ValueError, "IDs"):
            validate_pair(self.task, updated(self.private, task_id="sf2-" + "0"*24))

    def test_pair_digest_binding(self):
        altered = updated(self.task, instructions="A changed instruction")
        with self.assertRaisesRegex(ValueError, "digest"):
            validate_pair(altered, self.private)

    def test_pair_seed_identity_binding(self):
        change = self.private.generation.model_dump(mode="json")
        change["seed"] += 1
        with self.assertRaisesRegex(ValueError, "identity"):
            validate_pair(self.task, updated(self.private, generation=change))

    def test_pair_oracle_columns_binding(self):
        oracle = self.private.oracle.model_dump(mode="json")
        oracle["columns"] = ["region", "wrong"]
        with self.assertRaisesRegex(ValueError, "columns"):
            validate_pair(self.task, updated(self.private, oracle=oracle))

    def test_pair_oracle_cell_types(self):
        oracle = self.private.oracle.model_dump(mode="json")
        oracle["rows"][0][1] = True
        with self.assertRaisesRegex(ValueError, "type"):
            validate_pair(self.task, updated(self.private, oracle=oracle))

    def test_pair_family_group_binding(self):
        dataset = self.private.dataset.model_dump(mode="json")
        dataset["family_group"] = "other.family"
        with self.assertRaisesRegex(ValueError, "family group"):
            validate_pair(self.task, updated(self.private, dataset=dataset))

    def test_accepted_receipt_must_have_digests(self):
        report = validate_v2(self.bundle)
        with self.assertRaises(ValidationError):
            updated(report, private_sha256=None)

    def test_receipt_status_matches_checks(self):
        report = validate_v2(self.bundle)
        with self.assertRaises(ValidationError):
            updated(report, accepted=False)

    def test_generic_artifact_contract_supported_without_execution(self):
        public_data = self.task.model_dump(mode="json")
        public_data.update(domain="software_engineering", family="software.fix_bug",
                           subdomain="python_bugfix")
        public_data["expected_output"] = {
            "kind": "file_state", "description": "Modify the source file", "columns": [],
            "ordered": False,
        }
        ident = compute_task_id("software_engineering", "software.fix_bug",
                                self.private.generation, self.private.lineage, self.task.resource_budget)
        public_data["task_id"] = ident
        public = PublicTaskV2.model_validate_json(json.dumps(public_data))
        private_data = self.private.model_dump(mode="json")
        private_data.update(task_id=ident, public_sha256=digest_model(public))
        private_data["dataset"]["family_group"] = "software.fix_bug"
        private_data["oracle"] = {
            "kind": "artifact_evaluator", "reference_solution_path": "solution.py",
            "evaluator_path": "evaluate.py", "expected_output_path": None,
        }
        private_data["private_artifacts"] = [
            {"path": path, "role": role, "media_type": "text/x-python",
             "sha256": "0"*64, "size_bytes": 10}
            for path, role in (("solution.py", "reference_solution"), ("evaluate.py", "evaluator"),
                               ("tests/hidden.py", "hidden_test"))
        ]
        private_data["hidden_tests"] = ["tests/hidden.py"]
        private = PrivateEvaluatorV2.model_validate_json(json.dumps(private_data))
        self.assertIsInstance(private.oracle, ArtifactOracle)
        validate_pair(public, private)
        private_data["private_artifacts"].pop()
        with self.assertRaises(ValidationError):
            PrivateEvaluatorV2.model_validate_json(json.dumps(private_data))

    def test_valid_receipt_roundtrip(self):
        report = validate_v2(self.bundle)
        recovered = ValidationReceipt.model_validate_json(report.model_dump_json())
        self.assertEqual(recovered, report)
        self.assertEqual(report.public_sha256, digest_model(self.task))
        self.assertEqual(report.private_sha256, digest_model(self.private))


class DatasetContractTests(unittest.TestCase):
    def manifest(self, entries):
        return DatasetManifest(schema_version="0.2", kind="dataset_manifest",
                               dataset_id="research", dataset_version="0.2.0", entries=tuple(entries))

    def entry(self, number, family, split):
        return DatasetEntry(task_id="sf2-" + f"{number:024x}", family_group=family, split=split)

    def test_disjoint_family_splits_accepted(self):
        manifest = self.manifest([self.entry(1, "family.a", "train"),
                                  self.entry(2, "family.b", "evaluation"),
                                  self.entry(3, "family.a", "train")])
        self.assertEqual(len(manifest.entries), 3)

    def test_cross_family_split_leakage_rejected(self):
        with self.assertRaises(ValidationError):
            self.manifest([self.entry(1, "family.a", "train"),
                           self.entry(2, "family.a", "evaluation")])

    def test_duplicate_tasks_rejected(self):
        with self.assertRaises(ValidationError):
            self.manifest([self.entry(1, "family.a", "train"),
                           self.entry(1, "family.b", "validation")])

    def test_pilot_mix_rejected(self):
        with self.assertRaises(ValidationError):
            self.manifest([self.entry(1, "family.a", "pilot"),
                           self.entry(2, "family.b", "train")])
