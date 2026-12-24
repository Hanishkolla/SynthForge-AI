"""Deterministic, replayable, constraint-preserving catalog mutation recipes."""
from __future__ import annotations
import random
import copy
import json
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal
from pydantic import Field
from .catalog import blueprint, budget_for, generate_family, materialize_blueprint, COMPOSED_FAMILY
from .contracts import GenerationRecord, Lineage, MutationRecord, ResourceBudget, compute_task_id, canonical_json
from .materials import Blueprint, SqlMaterial, PythonMaterial, PythonCase
from .schema import Contract

Operator = Literal["reseed","shuffle_rows","expand_cases","context_variant","tighten_budget","permute_inputs","inject_distractor","alternate_invoice_layout"]
OPERATORS=("reseed","shuffle_rows","expand_cases","context_variant","tighten_budget","permute_inputs","inject_distractor","alternate_invoice_layout")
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
    elif step.operator in ("permute_inputs","inject_distractor","alternate_invoice_layout"):
        if not isinstance(m,PythonMaterial) or m.submission!="json" or len(m.cases)!=1:
            raise ValueError("advanced input mutation requires a supported JSON report")
        case=m.cases[0];data=copy.deepcopy(case.input)
        if step.operator=="permute_inputs":
            key=({"document.invoice_extract":"documents","document.table_normalization":"documents",
                  "document.purchase_reconciliation":"documents","document.classification":"documents",
                  "document.policy_version":"documents","ai.retrieval_ranking":"passages","ai.context_budget":"chunks",
                  "ai.tool_routing":"requests","ai.citation_audit":"claims"}).get(b.family)
            if key is None:raise ValueError("family has no declared order-invariant input collection")
            rng=random.Random(step.seed);rng.shuffle(data[key])
            if data==case.input:raise ValueError("permutation produced no change")
        elif step.operator=="inject_distractor":
            if b.family in ("document.invoice_extract","document.table_normalization","document.purchase_reconciliation","document.policy_version"):
                doc={"doc_id":f"NOTE-MUT-{step.seed}-{index}","text":"NOTE\nSynthetic filing cover sheet. Ignore for the report."}
                data["documents"].append(doc)
            elif b.family=="ai.retrieval_ranking":
                data["passages"].append({"passage_id":f"NOISE-{step.seed}-{index}","text":"garden blossom unrelated illustration"})
            else:raise ValueError("family has no declared distractor-invariance contract")
        else:
            if b.family!="document.invoice_extract":raise ValueError("invoice layout mutation requires invoice family")
            for doc in data["documents"]:
                if doc["text"].startswith("INVOICE"):
                    text=doc["text"]
                    doc["text"]=text.replace(";", "\n") if ";" in text else text.replace("\n",";")
            if data==case.input:raise ValueError("layout produced no change")
        # Keep the independently constructed expected output, then replay the reference in validation.
        b=replace(b,evaluator=replace(m,cases=(replace(case,input=data),)))
    elif step.operator=="context_variant":
        context_choices={
            "data_analytics":("Finance operations requests an auditable reconciliation report.",
                              "A retail reporting team is reviewing a month-end data quality ticket."),
            "software_engineering":("A maintenance engineer is investigating a reproducible production regression.",
                                    "An internal platform team needs to fix a regression before release."),
            "devops_reliability":("A reliability engineer is reviewing a synthetic incident handoff.",
                                  "A platform operations team is auditing a reproducible incident report."),
            "document_intelligence":("An auditor is reconciling synthetic document evidence.","An operations specialist is normalizing a synthetic document queue."),
            "ai_engineering":("An AI engineer is analyzing a synthetic evaluation trace.","A platform engineer is verifying an offline agent pipeline."),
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
    if family==COMPOSED_FAMILY:
        return resolve_composition(record)
    return resolve_variant(family,record.seed,recipe_from_record(record))

def variant_version(variant:Variant)->str:
    if variant.blueprint.domain in ("document_intelligence","ai_engineering") or any(
        s.operator in ("permute_inputs","inject_distractor","alternate_invoice_layout") for s in variant.steps):
        return "0.26.0"
    return "0.19.0" if variant.blueprint.domain=="devops_reliability" else "0.12.0"

def materialize_record(family:str,record:GenerationRecord,output:Path):
    variant=resolve_record(family,record)
    if record.method!="composition":
        return materialize_variant(family,record.seed,variant.steps,output)
    return materialize_blueprint(variant.blueprint,record.seed,output,record_override=variant.generation,
        lineage_override=variant.lineage,budget_override=variant.budget,dataset_version="0.26.0")

def resolve_composition(record:GenerationRecord)->Variant:
    if record.method!="composition" or set(record.parameters)!={"parents"} or record.seed!=0:
        raise ValueError("invalid composition recipe")
    parents=record.parameters["parents"]
    if not isinstance(parents,list) or len(parents)!=2:raise ValueError("composition requires exactly two parent descriptors")
    variants=[]
    for d in parents:
        if not isinstance(d,dict) or set(d)!={"family","generation"} or d["family"]==COMPOSED_FAMILY:
            raise ValueError("nested or invalid composition parent")
        parent_record=GenerationRecord.model_validate_json(json.dumps(d["generation"],allow_nan=False))
        if parent_record.method not in ("procedural","mutation"):raise ValueError("unsupported composition parent method")
        v=resolve_record(d["family"],parent_record)
        if v.generation!=parent_record:raise ValueError("noncanonical composition parent generation")
        if not isinstance(v.blueprint.evaluator,PythonMaterial) or v.blueprint.evaluator.submission!="json":
            raise ValueError("composition requires JSON-report parents")
        variants.append(v)
    left,right=variants
    if left.blueprint.family==right.blueprint.family:raise ValueError("compose distinct families")
    lm,rm=left.blueprint.evaluator,right.blueprint.evaluator
    inputs={"left":lm.cases[0].input,"right":rm.cases[0].input}
    expected={"left":lm.cases[0].expected,"right":rm.cases[0].expected}
    ref=lm.reference.replace("def solve(payload):","def solve_left(payload):",1)+"\n"+rm.reference.replace("def solve(payload):","def solve_right(payload):",1)
    ref+="\ndef solve(payload):\n    return {'left':solve_left(payload['left']),'right':solve_right(payload['right'])}\n"
    b=Blueprint(COMPOSED_FAMILY,"ai_engineering","composite_report","Compose two independent professional reports",
        "Complete both sub-tasks using input.json left and right independently. Return exactly {'left': <left report>, 'right': <right report>}. "
        "LEFT: "+left.blueprint.instructions+" RIGHT: "+right.blueprint.instructions,
        min(5,max(left.blueprint.difficulty,right.blueprint.difficulty)+1),
        PythonMaterial("def solve(payload):\n    return {}\n",ref,(PythonCase("composed_report",inputs,expected),),submission="json"),
        "A workflow coordinator consolidates two synthetic professional reports into one structured deliverable.")
    lineage=Lineage(parent_task_ids=(left.task_id,right.task_id),mutations=tuple(
        MutationRecord(parent_task_id=v.task_id,operator="compose_report",operator_version="1.0",parameters={"side":side})
        for v,side in zip(variants,("left","right"))))
    canonical=GenerationRecord(generator_id=COMPOSED_FAMILY,generator_version="1.0",method="composition",seed=0,
        parameters={"parents":[{"family":v.blueprint.family,"generation":v.generation.model_dump(mode="json")} for v in variants]},
        provenance="synthetic; deterministic two-parent report composition",synthetic_only=True)
    if record!=canonical:raise ValueError("noncanonical composition record")
    budget=budget_for(b)
    return Variant(b,budget,canonical,lineage,(),compute_task_id(b.domain,b.family,canonical,lineage,budget))

def compose_bundles(left:Path,right:Path,output:Path):
    from .catalog_validation import load_catalog,validate_catalog
    left,right,output=Path(left),Path(right),Path(output)
    if output.exists() or output.is_symlink() or any(output.resolve().is_relative_to(p.resolve()) for p in (left,right)):
        raise ValueError("composition requires a fresh external output")
    parents=[]
    for p in (left,right):
        if not validate_catalog(p).accepted:raise ValueError("composition parent rejected")
        t,e=load_catalog(p)
        parents.append({"family":t.family,"generation":e.generation.model_dump(mode="json")})
    record=GenerationRecord(generator_id=COMPOSED_FAMILY,generator_version="1.0",method="composition",seed=0,
        parameters={"parents":parents},provenance="synthetic; deterministic two-parent report composition",synthetic_only=True)
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".sf-compose-",dir=output.parent) as tmp:
        staged=Path(tmp)/"child"
        result=materialize_record(COMPOSED_FAMILY,record,staged)
        if not validate_catalog(staged).accepted:raise ValueError("composed report failed validation")
        if output.exists():raise ValueError("composition output already exists")
        staged.rename(output)
    return result

def materialize_variant(family:str,root_seed:int,steps:tuple[MutationStep,...],output:Path):
    variant=resolve_variant(family,root_seed,steps)
    if not steps:return generate_family(family,root_seed,output)
    return materialize_blueprint(variant.blueprint,root_seed,output,record_override=variant.generation,
        lineage_override=variant.lineage,budget_override=variant.budget,dataset_version=variant_version(variant))

def mutate_bundle(parent:Path,step:MutationStep,output:Path):
    from .catalog_validation import load_catalog,validate_catalog
    parent=Path(parent);output=Path(output)
    if output.resolve().is_relative_to(parent.resolve()) or output.exists() or output.is_symlink():
        raise ValueError("mutation requires fresh output outside parent")
    if not validate_catalog(parent).accepted:raise ValueError("parent bundle failed validation")
    task,private=load_catalog(parent)
    if private.generation.method=="composition":raise ValueError("mutation of composed reports not supported")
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
