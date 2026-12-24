"""Catalog validation: fail closed before executing trusted regenerated controls."""
from __future__ import annotations
import hashlib
import json
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from .catalog import SUPPORTED_CATALOG_FAMILIES, blueprint, generate_family
from .contracts import (
    PrivateEvaluatorV2, PublicTaskV2, ReceiptCheck, ValidationReceipt,
    canonical_json, digest_model, validate_pair, safe_relative_path,
)
from .general_scoring import DetailedScore, score_general_sql, score_python, score_json
from .materials import SqlMaterial
from .mutation import resolve_record, materialize_record
from .v2_bundle import model_json, read_json

_VALIDATOR="3.0"

def _inventory(bundle: Path) -> dict[str,Path]:
    if bundle.is_symlink() or not bundle.is_dir() or {p.name for p in bundle.iterdir()}!={"public","private"}:
        raise ValueError("bundle must have exactly public and private directories")
    result={}
    for dirname in ("public","private"):
        root=bundle/dirname
        if not root.is_dir() or root.is_symlink():raise ValueError("invalid visibility directory")
        for p in root.rglob("*"):
            if p.is_symlink():raise ValueError("symlinks forbidden")
            if p.is_dir():continue
            if not p.is_file() or p.stat().st_nlink>1 or p.stat().st_size>10_000_000:
                raise ValueError("invalid artifact type or size")
            relative=p.relative_to(root).as_posix();safe_relative_path(relative)
            result[f"{dirname}/{relative}"]=p
            if len(result)>1000:raise ValueError("artifact count limit exceeded")
    return result

def is_catalog_bundle(bundle: Path) -> bool:
    """Dispatch only by a known public family, before the stricter validator."""
    try:
        if bundle.is_symlink() or (bundle/"public").is_symlink():return False
        raw=read_json(bundle/"public/task.json")
        return raw.get("family") in SUPPORTED_CATALOG_FAMILIES
    except (OSError,ValueError,RecursionError):return False

def load_catalog(bundle: Path) -> tuple[PublicTaskV2,PrivateEvaluatorV2]:
    inventory=_inventory(bundle)
    if "public/task.json" not in inventory or "private/evaluator.json" not in inventory:
        raise ValueError("missing task/evaluator metadata")
    task=model_json(inventory["public/task.json"],PublicTaskV2)
    private=model_json(inventory["private/evaluator.json"],PrivateEvaluatorV2)
    if task.family not in SUPPORTED_CATALOG_FAMILIES:raise ValueError("unknown catalog family")
    return task,private

@dataclass(frozen=True)
class CatalogValidation:
    receipt: ValidationReceipt
    reference: DetailedScore | None
    controls: dict[str,DetailedScore]

def _make_receipt(checks, task=None, private=None):
    return ValidationReceipt(schema_version="0.2",kind="validation_receipt",validator_version=_VALIDATOR,
        task_id=task.task_id if task else None,public_sha256=digest_model(task) if task else None,
        private_sha256=digest_model(private) if private else None,
        accepted=all(c.passed for c in checks),checks=tuple(checks))

def content_fingerprint(task: PublicTaskV2) -> str:
    """Exact content signature excludes task ID and generation seed; not semantic dedup."""
    return hashlib.sha256(canonical_json({
        "domain":task.domain,"family":task.family,"instructions":task.instructions,
        "output":task.expected_output.model_dump(mode="json"),
        "artifacts":[a.model_dump(mode="json") for a in sorted(task.artifacts,key=lambda x:x.path)],
    })).hexdigest()

def validate_catalog_detailed(bundle: Path) -> CatalogValidation:
    task=None;private=None;checks=[];reference=None;controls={}
    def check(name,passed,detail="ok"):
        checks.append(ReceiptCheck(name=name,passed=passed,detail="ok" if passed else detail))
        return passed
    def finish():return CatalogValidation(_make_receipt(checks,task,private),reference,controls)
    try:
        inventory=_inventory(bundle);task,private=load_catalog(bundle)
        check("schema_layout",True)
    except (OSError,ValueError,TypeError,RecursionError):
        check("schema_layout",False,"invalid schema, bundle structure, or file type")
        return finish()
    try:
        validate_pair(task,private);check("contract_binding",True)
    except (ValueError,TypeError):
        check("contract_binding",False,"task identity, digest, or oracle binding mismatch")
        return finish()
    declared={f"public/{a.path}":a for a in task.artifacts}|{f"private/{a.path}":a for a in private.private_artifacts}
    if not check("artifact_inventory",set(inventory)==set(declared)|{"public/task.json","private/evaluator.json"},
                 "missing or unexpected artifact"):return finish()
    try:
        good=all(inventory[name].stat().st_size==a.size_bytes and
                 hashlib.sha256(inventory[name].read_bytes()).hexdigest()==a.sha256 for name,a in declared.items())
    except OSError:good=False
    if not check("artifact_integrity",good,"artifact hash or size mismatch"):return finish()
    # Recreate canonical task and evaluator from trusted generator; never execute a
    # reference or hidden-test file supplied by an unverified input bundle.
    try:
        variant=resolve_record(task.family,private.generation)
        b=variant.blueprint
        with tempfile.TemporaryDirectory(prefix="synthforge-regenerate-") as temp:
            expected=Path(temp)/"task"
            materialize_record(task.family,private.generation,expected)
            expected_task,expected_private=load_catalog(expected)
            metadata_ok=task==expected_task and private==expected_private
            bytes_ok=all(inventory[n].read_bytes()==(expected/n).read_bytes() for n in declared)
    except (OSError,ValueError,TypeError,RecursionError):metadata_ok=bytes_ok=False
    if not check("canonical_metadata",metadata_ok,"metadata differs from supported deterministic family"):return finish()
    if not check("seed_reproducibility",bytes_ok,"artifact content differs from regenerated material"):return finish()
    m=b.evaluator
    # Structural visibility: known reference file/query and hidden tests are never
    # published, public examples contain only explicitly public expected values.
    if isinstance(m,SqlMaterial):
        leak=any(name.startswith("public/") and m.reference.encode() in p.read_bytes()
                 for name,p in inventory.items())
    else:
        leak=any(name.startswith("public/") and m.reference.encode() in p.read_bytes()
                 for name,p in inventory.items()) or any(name.startswith("public/") and name.endswith("hidden_cases.json") for name in inventory)
    if not check("visibility_separation",not leak,"reference source found in public artifacts"):return finish()
    if isinstance(m,SqlMaterial):
        db=bundle/"public/database.sqlite"
        reference=score_general_sql(db,m.reference,m,task.resource_budget)
        rerun=score_general_sql(db,m.reference,m,task.resource_budget)
        for name,query in m.negatives.items():controls[name]=score_general_sql(db,query,m,task.resource_budget)
        controls["destructive_sql"]=score_general_sql(db,"DELETE FROM orders",m,task.resource_budget)
        case_valid=bool(m.rows) and bool(m.negatives)
    else:
        reference=score_python(m.reference,m,task.resource_budget,trusted=True)
        rerun=score_python(m.reference,m,task.resource_budget,trusted=True)
        controls["buggy_starter"]=score_python(m.starter,m,task.resource_budget,trusted=True)
        if m.submission=="python":
            hidden=tuple(c for c in m.cases if not c.public)
            public=tuple(c for c in m.cases if c.public)
            shortcut="def solve(payload):\n    return "+repr(public[0].expected)+"\n"
            controls["constant_public_answer"]=score_python(shortcut,replace(m,cases=hidden),task.resource_budget,trusted=True)
            case_valid=bool(public and hidden and len({c.name for c in m.cases})==len(m.cases))
        else:
            controls["empty_report"]=score_json({"mismatches":[]},m)
            case_valid=len(m.cases)==1
        if m.submission=="json":case_valid=case_valid and score_json(m.cases[0].expected,m).passed
    check("executable_cases",case_valid,"missing positive/negative case design")
    check("reference_correctness",reference.passed,"reference disagrees with independent expected output")
    check("reference_repeatability",reference.passed and rerun==reference,"reference repeatability failed")
    check("negative_controls",bool(controls) and all(not c.passed for c in controls.values()),"known incorrect solution accepted")
    check("resource_contract",task.resource_budget.max_tool_calls==1 and task.resource_budget.max_memory_mib is None
          and task.resource_budget.max_tokens is None,"unsupported resource budget")
    return finish()

def validate_catalog(bundle: Path) -> ValidationReceipt:
    return validate_catalog_detailed(bundle).receipt

def score_catalog(bundle: Path, candidate: str, submission: str, *, trusted_python: bool=False) -> DetailedScore:
    """Internal scorer assumes validated bundle, public CLI validates first."""
    task,private=load_catalog(bundle)
    b=resolve_record(task.family,private.generation).blueprint;m=b.evaluator
    if isinstance(m,SqlMaterial):
        if submission!="sql":raise ValueError("SQL family requires --sql-file")
        return score_general_sql(bundle/"public/database.sqlite",candidate,m,task.resource_budget)
    if m.submission!=submission:raise ValueError("submission type does not match task")
    if not candidate.strip() or len(candidate.encode())>task.resource_budget.max_input_bytes:
        return DetailedScore(False,0,0,1 if submission=="json" else len(m.cases),"candidate byte limit",0,1 if submission=="json" else len(m.cases))
    if submission=="python":return score_python(candidate,m,task.resource_budget,trusted=trusted_python)
    def unique(pairs):
        obj={}
        for k,v in pairs:
            if k in obj:raise ValueError("duplicate JSON key")
            obj[k]=v
        return obj
    def reject_constant(x):raise ValueError("nonfinite JSON")
    try: value=json.loads(candidate,object_pairs_hook=unique,parse_constant=reject_constant)
    except (ValueError,RecursionError):return DetailedScore(False,0,0,1,"invalid JSON",0,1)
    return score_json(value,m)
