"""Version 0.2 lifecycle contracts. Generic shapes, not generic execution engines."""
from __future__ import annotations

import hashlib
import json
import re
from typing import Annotated, Literal

from pydantic import Field, JsonValue, StringConstraints, model_validator, field_validator

from .schema import Contract, GenerationConfig

SCHEMA_V2 = "0.2"
Domain = Literal[
    "software_engineering", "data_engineering", "data_analytics",
    "devops_reliability", "document_intelligence", "ai_engineering",
]
Split = Literal["pilot", "train", "validation", "evaluation"]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_.-]{0,79}$")]
Version = Annotated[str, StringConstraints(pattern=r"^[0-9]+(?:\.[0-9]+){1,2}$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
TaskId = Annotated[str, StringConstraints(pattern=r"^sf2-[0-9a-f]{24}$")]
LegacyId = Annotated[str, StringConstraints(pattern=r"^sf-[0-9a-f]{24}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]

_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def safe_relative_path(value: str) -> str:
    """Portable bundle-relative paths; no traversal, drive, device or hidden segments."""
    parts = value.split("/")
    if len(value) > 240 or not parts or any(
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}", p)
        or p.endswith(".") or p.split(".")[0].upper() in _WINDOWS_RESERVED
        for p in parts
    ):
        raise ValueError("artifact path must be a normalized portable relative path")
    return value


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def digest_model(model: Contract) -> str:
    return hashlib.sha256(canonical_json(model.model_dump(mode="json"))).hexdigest()


def _unique(values: list[str], field: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"{field} must be unique")


class PublicArtifact(Contract):
    path: str
    role: Literal["input", "environment", "public_test", "supporting_material"]
    media_type: Text
    sha256: Digest
    size_bytes: int = Field(ge=0, le=1_000_000_000)

    @field_validator("path")
    @classmethod
    def public_path(cls, value: str) -> str:
        value = safe_relative_path(value)
        if value.casefold() == "task.json" or value.split("/")[0].casefold() == "private":
            raise ValueError("public artifact path is reserved")
        return value


class PrivateArtifact(Contract):
    path: str
    role: Literal["reference_solution", "hidden_test", "evaluator", "expected_output"]
    media_type: Text
    sha256: Digest
    size_bytes: int = Field(ge=0, le=1_000_000_000)

    @field_validator("path")
    @classmethod
    def private_path(cls, value: str) -> str:
        value = safe_relative_path(value)
        if value.casefold() == "evaluator.json" or value.split("/")[0].casefold() == "public":
            raise ValueError("private artifact path is reserved")
        return value


class ToolSpec(Contract):
    name: Identifier
    description: Text


class ResourceBudget(Contract):
    wall_time_ms: int = Field(ge=1, le=3_600_000)
    max_tool_calls: int = Field(ge=1, le=10_000)
    max_input_bytes: int = Field(ge=1, le=100_000_000)
    max_result_rows: int = Field(ge=1, le=1_000_000)
    max_memory_mib: int | None = Field(ge=1, le=1_048_576)
    max_tokens: int | None = Field(ge=1, le=10_000_000)


def pilot_budget() -> ResourceBudget:
    return ResourceBudget(wall_time_ms=1000, max_tool_calls=1, max_input_bytes=16_384,
                          max_result_rows=100, max_memory_mib=None, max_tokens=None)


class OutputColumn(Contract):
    name: Identifier
    data_type: Literal["text", "integer", "number", "boolean"]


class OutputSpec(Contract):
    kind: Literal["sql_rows", "file_state", "structured_json", "api_response", "text"]
    description: Text
    columns: tuple[OutputColumn, ...]
    ordered: bool

    @model_validator(mode="after")
    def validate_shape(self) -> OutputSpec:
        _unique([c.name for c in self.columns], "output column names")
        if self.kind == "sql_rows" and not self.columns:
            raise ValueError("SQL outputs require columns")
        if self.kind != "sql_rows" and (self.columns or self.ordered):
            raise ValueError("columns and ordering only apply to SQL rows")
        return self


class Difficulty(Contract):
    level: int = Field(ge=1, le=5)
    calibration: Literal["heuristic", "empirical"]
    evidence_ref: str | None

    @model_validator(mode="after")
    def require_evidence(self) -> Difficulty:
        if self.calibration == "empirical" and not (self.evidence_ref or "").strip():
            raise ValueError("empirical difficulty requires evidence")
        if self.calibration == "heuristic" and self.evidence_ref is not None:
            raise ValueError("heuristic difficulty must not claim calibration evidence")
        return self


class PublicTaskV2(Contract):
    schema_version: Literal["0.2"]
    kind: Literal["public_task"]
    task_id: TaskId
    domain: Domain
    subdomain: Identifier
    family: Identifier
    title: Text
    professional_context: Text
    instructions: Text
    artifacts: tuple[PublicArtifact, ...] = Field(min_length=1)
    initial_environment: tuple[str, ...]
    available_tools: tuple[ToolSpec, ...] = Field(min_length=1)
    constraints: tuple[Text, ...]
    public_tests: tuple[str, ...]
    expected_output: OutputSpec
    difficulty: Difficulty
    resource_budget: ResourceBudget

    @model_validator(mode="after")
    def check_references(self) -> PublicTaskV2:
        roles = {a.path: a.role for a in self.artifacts}
        _unique([a.path.casefold() for a in self.artifacts], "artifact paths")
        _unique(list(self.initial_environment), "environment references")
        _unique(list(self.public_tests), "public test references")
        _unique([t.name for t in self.available_tools], "tool names")
        if any(p not in roles or roles[p] not in ("input", "environment")
               for p in self.initial_environment):
            raise ValueError("environment must reference public input/environment artifacts")
        if any(roles.get(p) != "public_test" for p in self.public_tests):
            raise ValueError("public test references must point to public test artifacts")
        if set(self.public_tests) != {p for p, role in roles.items() if role == "public_test"}:
            raise ValueError("all public tests must be declared")
        return self


class GenerationRecord(Contract):
    generator_id: Identifier
    generator_version: Version
    method: Literal["template", "procedural", "constraint", "llm_assisted", "mutation",
                    "composition", "curriculum", "failure_driven"]
    seed: int = Field(ge=0, le=2**32 - 1)
    parameters: dict[str, JsonValue]
    provenance: Text
    synthetic_only: bool

    @field_validator("parameters")
    @classmethod
    def finite_parameters(cls, v: dict[str, JsonValue]) -> dict[str, JsonValue]:
        canonical_json(v)
        return v


class MutationRecord(Contract):
    parent_task_id: TaskId
    operator: Identifier
    operator_version: Version
    parameters: dict[str, JsonValue]

    @field_validator("parameters")
    @classmethod
    def finite_parameters(cls, v: dict[str, JsonValue]) -> dict[str, JsonValue]:
        canonical_json(v)
        return v


class Lineage(Contract):
    parent_task_ids: tuple[TaskId, ...]
    mutations: tuple[MutationRecord, ...]

    @model_validator(mode="after")
    def validate_lineage(self) -> Lineage:
        _unique(list(self.parent_task_ids), "parent IDs")
        parents = set(self.parent_task_ids)
        if {step.parent_task_id for step in self.mutations} != parents:
            raise ValueError("every parent must have a mutation record and vice versa")
        return self


class MigrationRecord(Contract):
    source_schema_version: Literal["0.1"]
    source_task_id: LegacyId
    source_public_sha256: Digest
    source_private_sha256: Digest


class DatasetMembership(Contract):
    dataset_id: Identifier
    dataset_version: Version
    family_group: Identifier
    split: Split


class RubricCriterion(Contract):
    criterion_id: Identifier
    description: Text
    points: int = Field(ge=1, le=1000)


class ScoringRubric(Contract):
    criteria: tuple[RubricCriterion, ...] = Field(min_length=1, max_length=100)
    passing_points: int = Field(ge=1)
    policy: Literal["all_or_nothing", "partial_credit"]

    @model_validator(mode="after")
    def check_points(self) -> ScoringRubric:
        _unique([c.criterion_id for c in self.criteria], "rubric criterion IDs")
        total = sum(c.points for c in self.criteria)
        if self.passing_points > total:
            raise ValueError("passing points exceed total rubric points")
        if self.policy == "all_or_nothing" and self.passing_points != total:
            raise ValueError("all_or_nothing requires every point")
        return self


class SqlOracle(Contract):
    kind: Literal["sql_exact_rows"]
    reference_sql: Text
    columns: tuple[Identifier, ...] = Field(min_length=1)
    rows: tuple[tuple[JsonValue, ...], ...]

    @model_validator(mode="after")
    def check_rows(self) -> SqlOracle:
        _unique(list(self.columns), "oracle column names")
        for row in self.rows:
            if len(row) != len(self.columns):
                raise ValueError("oracle row width differs from columns")
            if any(isinstance(v, (dict, list)) for v in row):
                raise ValueError("SQL oracle cells must be scalar")
            canonical_json(row)
        return self


class ArtifactOracle(Contract):
    kind: Literal["artifact_evaluator"]
    reference_solution_path: str
    evaluator_path: str
    expected_output_path: str | None

    _safe = field_validator("reference_solution_path", "evaluator_path")(safe_relative_path)

    @field_validator("expected_output_path")
    @classmethod
    def valid_optional_path(cls, v: str | None) -> str | None:
        return safe_relative_path(v) if v is not None else None


class CostEstimate(Contract):
    external_api_usd_micros: int | None = Field(ge=0)
    note: Text


class QualityMetric(Contract):
    name: Literal["diversity", "realism", "difficulty", "correctness", "learnability", "efficiency"]
    status: Literal["unmeasured", "measured"]
    value: float | None = Field(allow_inf_nan=False)
    unit: str | None
    evidence_ref: str | None

    @model_validator(mode="after")
    def check_evidence(self) -> QualityMetric:
        values = (self.value, self.unit, self.evidence_ref)
        if self.status == "unmeasured" and any(v is not None for v in values):
            raise ValueError("unmeasured metric cannot contain a result")
        if self.status == "measured" and (
            self.value is None or not (self.unit or "").strip()
            or not (self.evidence_ref or "").strip()
        ):
            raise ValueError("measured metric requires value, unit and evidence")
        return self


class PrivateEvaluatorV2(Contract):
    schema_version: Literal["0.2"]
    kind: Literal["private_evaluator"]
    task_id: TaskId
    public_sha256: Digest
    generation: GenerationRecord
    lineage: Lineage
    dataset: DatasetMembership
    private_artifacts: tuple[PrivateArtifact, ...]
    hidden_tests: tuple[str, ...]
    oracle: Annotated[SqlOracle | ArtifactOracle, Field(discriminator="kind")]
    rubric: ScoringRubric
    estimated_cost: CostEstimate
    quality_metrics: tuple[QualityMetric, ...]
    migration: MigrationRecord | None
    validation_policy: Identifier

    @model_validator(mode="after")
    def check_private(self) -> PrivateEvaluatorV2:
        if self.task_id in self.lineage.parent_task_ids:
            raise ValueError("task cannot be its own parent")
        if self.generation.method in ("mutation", "composition") and not self.lineage.parent_task_ids:
            raise ValueError("mutation/composition requires parent lineage")
        if self.lineage.parent_task_ids and self.generation.method not in (
            "mutation", "composition", "curriculum", "failure_driven"
        ):
            raise ValueError("parent lineage conflicts with generation method")
        roles = {a.path: a.role for a in self.private_artifacts}
        _unique([a.path.casefold() for a in self.private_artifacts], "private artifact paths")
        _unique(list(self.hidden_tests), "hidden tests")
        if set(self.hidden_tests) != {p for p, role in roles.items() if role == "hidden_test"}:
            raise ValueError("hidden tests must match declared private test artifacts")
        _unique([m.name for m in self.quality_metrics], "quality metric names")
        if isinstance(self.oracle, ArtifactOracle):
            if roles.get(self.oracle.reference_solution_path) != "reference_solution":
                raise ValueError("reference solution must reference private artifact")
            if roles.get(self.oracle.evaluator_path) != "evaluator":
                raise ValueError("evaluator must reference private artifact")
            if (self.oracle.expected_output_path is not None
                    and roles.get(self.oracle.expected_output_path) != "expected_output"):
                raise ValueError("expected output must reference private artifact")
        return self


def compute_task_id(domain: Domain, family: str, generation: GenerationRecord,
                    lineage: Lineage, budget: ResourceBudget) -> str:
    payload = {
        "schema_version": SCHEMA_V2, "domain": domain, "family": family,
        "generation": generation.model_dump(mode="json"),
        "lineage": lineage.model_dump(mode="json"),
        "resource_budget": budget.model_dump(mode="json"),
    }
    return "sf2-" + hashlib.sha256(canonical_json(payload)).hexdigest()[:24]


def validate_pair(task: PublicTaskV2, private: PrivateEvaluatorV2) -> None:
    """Cross-document invariants; not a substitute for executable task validation."""
    if task.task_id != private.task_id:
        raise ValueError("public/private task IDs differ")
    if digest_model(task) != private.public_sha256:
        raise ValueError("private evaluator is not bound to public contract digest")
    if task.task_id != compute_task_id(task.domain, task.family, private.generation,
                                       private.lineage, task.resource_budget):
        raise ValueError("task identity does not match generation/lineage/budget")
    if private.dataset.family_group != task.family:
        raise ValueError("dataset family group must equal task family")
    if isinstance(private.oracle, SqlOracle):
        if task.expected_output.kind != "sql_rows":
            raise ValueError("SQL oracle requires SQL output")
        columns = task.expected_output.columns
        if tuple(c.name for c in columns) != private.oracle.columns:
            raise ValueError("oracle columns differ from public output")
        allowed = {"text": (str,), "integer": (int,), "number": (int, float), "boolean": (bool,)}
        for row in private.oracle.rows:
            if any(type(value) not in allowed[column.data_type] for column, value in zip(columns, row)):
                raise ValueError("oracle cell type differs from public output")
    elif task.expected_output.kind == "sql_rows":
        raise ValueError("SQL output requires SQL oracle")


class DatasetEntry(Contract):
    task_id: TaskId
    family_group: Identifier
    split: Split


class DatasetManifest(Contract):
    schema_version: Literal["0.2"]
    kind: Literal["dataset_manifest"]
    dataset_id: Identifier
    dataset_version: Version
    entries: tuple[DatasetEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_splits(self) -> DatasetManifest:
        _unique([e.task_id for e in self.entries], "task IDs")
        splits = {e.split for e in self.entries}
        if "pilot" in splits and len(splits) > 1:
            raise ValueError("pilot entries cannot mix with training/evaluation splits")
        families: dict[str, Split] = {}
        for entry in self.entries:
            if entry.family_group in families and families[entry.family_group] != entry.split:
                raise ValueError("task family crosses dataset splits")
            families[entry.family_group] = entry.split
        return self


class ReceiptCheck(Contract):
    name: Identifier
    passed: bool
    detail: Text


class ValidationReceipt(Contract):
    schema_version: Literal["0.2"]
    kind: Literal["validation_receipt"]
    validator_version: Version
    task_id: TaskId | None
    public_sha256: Digest | None
    private_sha256: Digest | None
    accepted: bool
    checks: tuple[ReceiptCheck, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_outcome(self) -> ValidationReceipt:
        _unique([c.name for c in self.checks], "validation check names")
        if self.accepted != all(c.passed for c in self.checks):
            raise ValueError("receipt status disagrees with checks")
        if self.accepted and not all((self.task_id, self.public_sha256, self.private_sha256)):
            raise ValueError("accepted receipt needs identity and both contract digests")
        return self

    def as_dict(self) -> dict:
        return self.model_dump(mode="json")


class PilotConfiguration(Contract):
    schema_version: Literal["0.2"]
    kind: Literal["pilot_configuration"]
    generation: GenerationConfig
    dataset_version: Version
    resource_budget: ResourceBudget

    @model_validator(mode="after")
    def check_supported_budget(self) -> PilotConfiguration:
        b = self.resource_budget
        if not (100 <= b.wall_time_ms <= 1000 and 512 <= b.max_input_bytes <= 16_384
                and 4 <= b.max_result_rows <= 100 and b.max_tool_calls == 1
                and b.max_memory_mib is None and b.max_tokens is None):
            raise ValueError("pilot only supports 100–1000 ms, 512–16384 SQL bytes, "
                             "4–100 rows, one candidate query, no memory/token budget")
        return self


def default_pilot_config(generation: GenerationConfig) -> PilotConfiguration:
    return PilotConfiguration(schema_version="0.2", kind="pilot_configuration",
                              generation=generation, dataset_version="0.2.0",
                              resource_budget=pilot_budget())
