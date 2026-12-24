"""Deterministic, replayable, constraint-preserving catalog mutation recipes."""
from __future__ import annotations
import random
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal
from pydantic import Field
from .catalog import blueprint, budget_for, generate_family, materialize_blueprint
from .contracts import GenerationRecord, Lineage, MutationRecord, ResourceBudget, compute_task_id, canonical_json
from .materials import Blueprint, SqlMaterial, PythonMaterial
from .schema import Contract

Operator = Literal["reseed","shuffle_rows","expand_cases","context_variant","tighten_budget"]
OPERATORS=("reseed","shuffle_rows","expand_cases","context_variant","tighten_budget")
MAX_DEPTH=6

class MutationStep(Contract):
    operator: Operator
    seed: int = Field(ge=0,le=2**32-1)

class MutationRecipe(Contract):
    steps: tuple[MutationStep,...]=Field(min_length=1,max_length=MAX_DEPTH)

@dataclass(frozen=True)
class Variant:
    blueprint: Blueprint
    budget: ResourceBudget
    generation: GenerationRecord
    lineage: Lineage
    steps: tuple[MutationStep,...]
    task_id: str

def _root_record(family: str,seed: int)->GenerationRecord:
    return GenerationRecord(generator_id=family,generator_version="1.0",method="procedural",seed=seed,
        parameters={},provenance="synthetic; no external data",synthetic_only=True)

def _apply(b: Blueprint,budget: ResourceBudget,step: MutationStep,index: int) -> tuple[Blueprint,ResourceBudget]:
    m=b.evaluator
    if step.operator=="reseed":
        if index!=0:raise ValueError("reseed must be first operator in recipe")
        alt=blueprint(b.family,step.seed)
        if alt.evaluator==m:raise ValueError("reseed produced no change")
        b=replace(b,evaluator=alt.evaluator)
    elif step.operator=="shuffle_rows":
        if not isinstance(m,SqlMaterial):raise ValueError("shuffle_rows requires SQL material")
        rng=random.Random(step.seed);tables=[]
        for table in m.tables:
            rows=list(table.rows);rng.shuffle(rows);tables.append(replace(table,rows=tuple(rows)))
        if tuple(tables)==m.tables:raise ValueError("shuffle produced no change")
        b=replace(b,evaluator=replace(m,tables=tuple(tables)))
    elif step.operator=="expand_cases":
        if not isinstance(m,PythonMaterial) or m.submission!="python":raise ValueError("expand_cases requires Python repair task")
        other=blueprint(b.family,step.seed).evaluator
        seen={canonical_json(c.input) for c in m.cases};added=[]
        for c in other.cases:
            signature=canonical_json(c.input)
            if signature not in seen:
                seen.add(signature);added.append(replace(c,name=f"mut_{index+1}_{c.name}",public=False))
        if not added or len(m.cases)+len(added)>40:raise ValueError("case expansion empty or exceeds 40-case cap")
        b=replace(b,evaluator=replace(m,cases=m.cases+tuple(added)))
    elif step.operator=="context_variant":
        context_choices={
            "data_analytics":("Finance operations requests an auditable reconciliation report.",
                              "A retail reporting team is reviewing a month-end data quality ticket."),
            "software_engineering":("A maintenance engineer is investigating a reproducible production regression.",
                                    "An internal platform team needs to fix a regression before release."),
            "devops_reliability":("A reliability engineer is reviewing a synthetic incident handoff.",
                                  "A platform operations team is auditing a reproducible incident report."),
            "data_engineering":("A batch ingestion team is resolving a data contract incident.",
                                "A data platform engineer is preparing a quality-controlled handoff."),
        }
        text=context_choices[b.domain][step.seed%2]
        if b.context==text:raise ValueError("context mutation produced no change")
        b=replace(b,context=text)
    elif step.operator=="tighten_budget":
        # Constraint change, not evidence of calibrated difficulty.
        cap=750 if isinstance(m,SqlMaterial) else 2000
        limit=8192
        rows=50 if isinstance(m,SqlMaterial) else budget.max_result_rows
        changed=budget.model_copy(update={"wall_time_ms":min(budget.wall_time_ms,cap),
                 "max_input_bytes":min(budget.max_input_bytes,limit),
                 "max_result_rows":min(budget.max_result_rows,rows)})
        if changed==budget:raise ValueError("budget already tightened")
        budget=changed
    else:raise ValueError("unknown mutation")
    return b,budget

def resolve_variant(family:str,root_seed:int,steps:tuple[MutationStep,...]=()) -> Variant:
    if len(steps)>MAX_DEPTH:raise ValueError("mutation depth exceeds cap")
    b=blueprint(family,root_seed);budget=budget_for(b)
    generation=_root_record(family,root_seed);lineage=Lineage(parent_task_ids=(),mutations=())
    ident=compute_task_id(b.domain,family,generation,lineage,budget)
    for i,step in enumerate(steps):
        b,budget=_apply(b,budget,step,i)
        lineage=Lineage(parent_task_ids=(ident,),mutations=(MutationRecord(parent_task_id=ident,
            operator=step.operator,operator_version="1.0",parameters={"seed":step.seed}),))
        generation=GenerationRecord(generator_id=family,generator_version="1.0",method="mutation",seed=root_seed,
            parameters={"steps":[s.model_dump(mode="json") for s in steps[:i+1]]},
            provenance="synthetic; deterministic catalog mutation recipe",synthetic_only=True)
        ident=compute_task_id(b.domain,family,generation,lineage,budget)
    return Variant(b,budget,generation,lineage,steps,ident)

def recipe_from_record(record:GenerationRecord)->tuple[MutationStep,...]:
    if record.method=="procedural":
        if record.parameters:raise ValueError("unsupported procedural parameters")
        return ()
    if record.method!="mutation":raise ValueError("unsupported catalog generation method")
    import json
    return MutationRecipe.model_validate_json(json.dumps(record.parameters,allow_nan=False)).steps

def resolve_record(family:str,record:GenerationRecord)->Variant:
    return resolve_variant(family,record.seed,recipe_from_record(record))

def materialize_variant(family:str,root_seed:int,steps:tuple[MutationStep,...],output:Path):
    variant=resolve_variant(family,root_seed,steps)
    if not steps:return generate_family(family,root_seed,output)
    return materialize_blueprint(variant.blueprint,root_seed,output,record_override=variant.generation,
        lineage_override=variant.lineage,budget_override=variant.budget,dataset_version="0.19.0" if variant.blueprint.domain=="devops_reliability" else "0.12.0")

def mutate_bundle(parent:Path,step:MutationStep,output:Path):
    from .catalog_validation import load_catalog,validate_catalog
    parent=Path(parent);output=Path(output)
    if output.resolve().is_relative_to(parent.resolve()) or output.exists() or output.is_symlink():
        raise ValueError("mutation requires fresh output outside parent")
    if not validate_catalog(parent).accepted:raise ValueError("parent bundle failed validation")
    task,private=load_catalog(parent)
    prior=resolve_record(task.family,private.generation)
    if prior.task_id!=task.task_id:raise ValueError("parent identity does not match recipe")
    steps=prior.steps+(step,)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".synthforge-mutate-",dir=output.parent) as temp:
        child=Path(temp)/"child"
        result=materialize_variant(task.family,private.generation.seed,steps,child)
        receipt=validate_catalog(child)
        if not receipt.accepted:raise ValueError("mutated bundle failed validation; not published")
        if output.exists() or output.is_symlink():raise FileExistsError(str(output))
        child.rename(output)
    return result
