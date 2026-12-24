"""Current pilot adapter, schema migration, validation receipts and scoring."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import TypeVar

from pydantic import ValidationError

from .contracts import (
    ArtifactOracle, CostEstimate, DatasetMembership, Difficulty, GenerationRecord,
    Lineage, MigrationRecord, OutputColumn, OutputSpec, PilotConfiguration,
    PrivateEvaluatorV2, PublicArtifact, PublicTaskV2, QualityMetric, ReceiptCheck,
    RubricCriterion, ScoringRubric, SqlOracle, ToolSpec, ValidationReceipt,
    compute_task_id, default_pilot_config, digest_model, validate_pair,
)
from .generator import build_public, generate
from .schema import Contract, FAMILY, GenerationConfig, ManifestEntry, PrivateEvaluator, PublicTask, RevenueRow
from .scoring import Score, score_sql
from .validation import _check_tree, load_bundle, validate, validate_loaded

_VALIDATOR_VERSION = "2.0"
_DATASET_ID = "synthforge.analytics.pilot"
ModelT = TypeVar("ModelT", bound=Contract)


def read_json(path: Path) -> dict:
    """Read bounded JSON, rejecting duplicate keys and nonstandard numeric constants."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 10_000_000:
        raise ValueError("invalid JSON file")
    def unique_object(pairs: list[tuple]) -> dict:
        result: dict = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON object key")
            result[key] = value
        return result
    def reject_constant(value: str) -> None:
        raise ValueError("nonfinite JSON constant")
    data = json.loads(path.read_bytes(), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)
    if not isinstance(data, dict):
        raise ValueError("JSON document must be an object")
    return data


def model_json(path: Path, model_class: type[ModelT]) -> ModelT:
    # JSON mode preserves strict JSON list->tuple and nested contract conversion.
    raw = read_json(path)
    return model_class.model_validate_json(json.dumps(raw, allow_nan=False))


def bundle_version(bundle: Path) -> str:
    _check_tree(bundle)
    public_version = read_json(bundle / "public/task.json").get("schema_version")
    private_version = read_json(bundle / "private/evaluator.json").get("schema_version")
    if public_version != private_version or public_version not in ("0.1", "0.2"):
        raise ValueError("missing, unsupported, or mismatched schema version")
    return public_version


def _build_contracts(legacy: PublicTask, evaluator: PrivateEvaluator, config: PilotConfiguration,
                     *, migration: MigrationRecord | None = None) -> tuple[PublicTaskV2, PrivateEvaluatorV2]:
    generation = GenerationRecord(
        generator_id=FAMILY, generator_version="1.0", method="procedural",
        seed=legacy.config.seed,
        parameters={"month": legacy.config.month, "random_orders": legacy.config.random_orders},
        provenance="synthetic; no external data", synthetic_only=True,
    )
    lineage = Lineage(parent_task_ids=(), mutations=())
    identity = compute_task_id("data_analytics", FAMILY, generation, lineage, config.resource_budget)
    artifacts = tuple(PublicArtifact(
        path=item.name, role="environment" if item.name == "database.sqlite" else "input",
        media_type="application/vnd.sqlite3" if item.name == "database.sqlite" else "text/csv",
        sha256=item.sha256, size_bytes=item.size_bytes,
    ) for item in legacy.artifacts)
    public = PublicTaskV2(
        schema_version="0.2", kind="public_task", task_id=identity, domain="data_analytics",
        subdomain="sql_analytics", family=FAMILY, title=legacy.title,
        professional_context=legacy.professional_context, instructions=legacy.instructions,
        artifacts=artifacts, initial_environment=("database.sqlite",),
        available_tools=(
            ToolSpec(name="sqlite_select", description="Read-only SQL query"),
            ToolSpec(name="csv_inspection", description="Inspect synthetic CSV inputs"),
        ),
        constraints=tuple(legacy.constraints), public_tests=(),
        expected_output=OutputSpec(
            kind="sql_rows", description="Exact paid revenue in integer cents grouped by region.",
            columns=(OutputColumn(name="region", data_type="text"),
                     OutputColumn(name="revenue_cents", data_type="integer")), ordered=True,
        ),
        difficulty=Difficulty(level=1, calibration="heuristic", evidence_ref=None),
        resource_budget=config.resource_budget,
    )
    private = PrivateEvaluatorV2(
        schema_version="0.2", kind="private_evaluator", task_id=identity,
        public_sha256=digest_model(public), generation=generation, lineage=lineage,
        dataset=DatasetMembership(dataset_id=_DATASET_ID, dataset_version=config.dataset_version,
                                  family_group=FAMILY, split="pilot"),
        private_artifacts=(), hidden_tests=(),
        oracle=SqlOracle(kind="sql_exact_rows", reference_sql=evaluator.reference_sql,
                         columns=("region", "revenue_cents"),
                         rows=tuple((r.region, r.revenue_cents) for r in evaluator.expected_rows)),
        rubric=ScoringRubric(
            criteria=(RubricCriterion(criterion_id="exact_result",
                       description="Exact ordered columns, types and rows", points=1),),
            passing_points=1, policy="all_or_nothing",
        ),
        estimated_cost=CostEstimate(external_api_usd_micros=0,
                                    note="No paid API calls; local compute cost not measured."),
        quality_metrics=tuple(QualityMetric(name=name, status="unmeasured", value=None,
                                          unit=None, evidence_ref=None)
                              for name in ("diversity", "realism", "difficulty", "correctness",
                                           "learnability", "efficiency")),
        migration=migration, validation_policy="pilot_sql_v2",
    )
    validate_pair(public, private)
    return public, private


def _write_contracts(path: Path, public: PublicTaskV2, private: PrivateEvaluatorV2) -> None:
    (path / "public/task.json").write_text(public.model_dump_json(indent=2) + "\n", encoding="utf-8")
    (path / "private/evaluator.json").write_text(private.model_dump_json(indent=2) + "\n", encoding="utf-8")


def _publish(staged: Path, output: Path) -> None:
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"bundle already exists: {output}")
    staged.rename(output)


def generate_v2(config: PilotConfiguration, output: Path) -> PublicTaskV2:
    """Reuse the verified generator v1.0, with upgraded contracts and distinct identity."""
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"bundle already exists: {output}")
    with tempfile.TemporaryDirectory(prefix=".synthforge-v2-", dir=output.parent) as tmp:
        staged = Path(tmp) / "bundle"
        generate(config.generation, staged)
        legacy, evaluator = load_bundle(staged)
        public, private = _build_contracts(legacy, evaluator, config)
        _write_contracts(staged, public, private)
        _publish(staged, output)
    return public


def migrate_v1(source: Path, output: Path) -> PublicTaskV2:
    """Validate old bundle; copy unchanged artifacts; write new contracts only."""
    if bundle_version(source) != "0.1":
        raise ValueError("migration supports only 0.1 -> 0.2")
    if output.resolve().is_relative_to(source.resolve()):
        raise ValueError("migration output must be outside source bundle")
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"bundle already exists: {output}")
    report = validate(source)
    if not report.accepted:
        raise ValueError("legacy bundle failed validation; migration refused")
    legacy, evaluator = load_bundle(source)
    migration = MigrationRecord(source_schema_version="0.1", source_task_id=legacy.task_id,
                                source_public_sha256=digest_model(legacy),
                                source_private_sha256=digest_model(evaluator))
    config = default_pilot_config(legacy.config)
    public, private = _build_contracts(legacy, evaluator, config, migration=migration)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".synthforge-migrate-", dir=output.parent) as tmp:
        staged = Path(tmp) / "bundle"
        (staged / "public").mkdir(parents=True)
        (staged / "private").mkdir(mode=0o700)
        for item in legacy.artifacts:
            shutil.copyfile(source / "public" / item.name, staged / "public" / item.name)
        _write_contracts(staged, public, private)
        if not validate_v2(staged).accepted:
            raise ValueError("migrated bundle failed validation")
        _publish(staged, output)
    return public


def load_v2(bundle: Path) -> tuple[PublicTaskV2, PrivateEvaluatorV2]:
    if bundle_version(bundle) != "0.2":
        raise ValueError("expected v0.2 pilot bundle")
    return (model_json(bundle / "public/task.json", PublicTaskV2),
            model_json(bundle / "private/evaluator.json", PrivateEvaluatorV2))


def _legacy_views(task: PublicTaskV2, private: PrivateEvaluatorV2) -> tuple[PublicTask, PrivateEvaluator]:
    """Translate a supported v2 pilot into the original verified executable contract."""
    if private.generation.generator_id != FAMILY or private.generation.generator_version != "1.0":
        raise ValueError("unsupported pilot generator version")
    if isinstance(private.oracle, ArtifactOracle):
        raise ValueError("artifact oracle execution is not implemented")
    config = GenerationConfig(seed=private.generation.seed, **private.generation.parameters)
    manifest = [ManifestEntry(name=a.path, sha256=a.sha256, size_bytes=a.size_bytes)
                for a in task.artifacts]
    canonical = build_public(config, manifest)
    evaluator = PrivateEvaluator(
        task_id=canonical.task_id, reference_sql=private.oracle.reference_sql,
        expected_rows=[RevenueRow(region=row[0], revenue_cents=row[1])
                       for row in private.oracle.rows],
    )
    return canonical, evaluator


def _receipt(checks: list[ReceiptCheck], task: PublicTaskV2 | None = None,
             private: PrivateEvaluatorV2 | None = None) -> ValidationReceipt:
    return ValidationReceipt(
        schema_version="0.2", kind="validation_receipt", validator_version=_VALIDATOR_VERSION,
        task_id=task.task_id if task else None,
        public_sha256=digest_model(task) if task else None,
        private_sha256=digest_model(private) if private else None,
        accepted=all(c.passed for c in checks), checks=tuple(checks),
    )


def _safe_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        # Researcher gets the invalid field path, not raw input or private solution text.
        errors = exc.errors(include_input=False, include_url=False, include_context=False)
        return "schema error at " + ", ".join(".".join(map(str, e["loc"])) or "root" for e in errors[:8])
    return "invalid bundle structure or contract metadata"


def validate_v2(bundle: Path) -> ValidationReceipt:
    checks: list[ReceiptCheck] = []
    def record(name: str, passed: bool, detail: str = "ok") -> None:
        checks.append(ReceiptCheck(name=name, passed=passed, detail=detail if not passed else "ok"))

    try:
        task, private = load_v2(bundle)
        record("v2_layout_schema", True)
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        record("v2_layout_schema", False, _safe_error(exc))
        return _receipt(checks)
    try:
        validate_pair(task, private)
        record("v2_pair_binding", True)
    except ValueError as exc:
        record("v2_pair_binding", False, str(exc))
        return _receipt(checks, task, private)
    try:
        legacy, evaluator = _legacy_views(task, private)
        config = PilotConfiguration(
            schema_version="0.2", kind="pilot_configuration", generation=legacy.config,
            dataset_version=private.dataset.dataset_version, resource_budget=task.resource_budget,
        )
        expected_public, expected_private = _build_contracts(legacy, evaluator, config,
                                                              migration=private.migration)
        # All pilot metadata must match a supported configuration. Oracle answers/reference
        # are independently tested below, not assumed correct by this comparison.
        if task != expected_public or private != expected_private:
            raise ValueError("unsupported or altered pilot contract metadata")
        if private.migration and private.migration.source_task_id != legacy.task_id:
            raise ValueError("migration source identity does not match legacy configuration")
        record("v2_pilot_contract", True)
    except (ValueError, TypeError, IndexError) as exc:
        record("v2_pilot_contract", False, _safe_error(exc))
        return _receipt(checks, task, private)
    report = validate_loaded(bundle, legacy, evaluator, budget=task.resource_budget)
    checks.extend(ReceiptCheck(name=c.name, passed=c.passed, detail=c.detail) for c in report.checks)
    return _receipt(checks, task, private)


def score_v2(bundle: Path, sql: str, task: PublicTaskV2,
             private: PrivateEvaluatorV2) -> Score:
    """Score a researcher-supplied query; caller must have accepted the validation report."""
    validate_pair(task, private)
    legacy, evaluator = _legacy_views(task, private)
    return score_sql(bundle / "public/database.sqlite", sql, legacy, evaluator,
                     budget=task.resource_budget)
