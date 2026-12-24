"""Controlled, train-only feedback loop. No held-out evaluation access."""
from __future__ import annotations
import json
from pathlib import Path
from .agents import BaselineAgent,evaluate_bundle
from .catalog_validation import load_catalog,validate_catalog_detailed,content_fingerprint
from .failures import classify
from .mutation import MutationStep,mutate_bundle,resolve_record
from .registry import read_snapshot,verify_snapshot,publish,active_version,logical_fingerprint,compare_versions
from .materials import PythonMaterial

def _pick_operator(task,private,category):
    variant=resolve_record(task.family,private.generation)
    # Only direct train roots used here; deterministic failure-driven selection,
    # not a claim that the mutation improves model performance.
    if isinstance(variant.blueprint.evaluator,PythonMaterial) and variant.blueprint.evaluator.submission=="python" and category=="executable_case_failure":
        return "expand_cases"
    if task.family in ("document.invoice_extract","document.table_normalization","document.purchase_reconciliation","document.policy_version","ai.retrieval_ranking"):
        return "inject_distractor"
    return "reseed"

def improve(registry:Path,source_version:str,target_version:str,output:Path,*,seed=42,max_candidates=12):
    if type(seed) is not int or not 0<=seed<2**32 or not 1<=max_candidates<=100:
        raise ValueError("invalid improvement configuration")
    if active_version(registry)!=source_version:raise ValueError("source must be active registry version")
    source=read_snapshot(registry,source_version)
    # Check memberships BEFORE executing/reading evaluator content. Never examine
    # validation/evaluation/benchmark outcomes for feedback.
    if any(e.split!="train" for e in source.entries):
        raise ValueError("improvement requires exclusively train-split snapshot")
    verify_snapshot(registry,source_version)
    output=Path(output)
    if output.resolve().is_relative_to(registry.resolve()):raise ValueError("improvement output must be outside registry")
    output.mkdir(parents=True,exist_ok=False)
    accepted=output/"accepted";accepted.mkdir();quarantine=output/"quarantine";quarantine.mkdir()
    retained={e.task_id:registry/"objects"/e.object_id/"bundle" for e in source.entries}
    original=dict(retained)
    exact={e.exact_fingerprint:e.task_id for e in source.entries}
    logical={e.logical_fingerprint:e.task_id for e in source.entries}
    baseline=BaselineAgent()
    before=[evaluate_bundle(p,baseline) for p in retained.values()]
    failures={r["task_id"]:classify(r)["category"] for r in before}
    records=[];added=0;replaced=0;expanded_cases=0
    for entry in source.entries:
        if len(records)>=max_candidates:break
        category=failures[entry.task_id]
        if category=="success":continue
        parent=original[entry.task_id];task,private=load_catalog(parent)
        if private.generation.method!="procedural":continue
        op=_pick_operator(task,private,category)
        child_path=accepted/f"candidate-{len(records):03d}"
        step=MutationStep(operator=op,seed=(seed+len(records)*17+1)%2**32)
        report={"parent_task_id":entry.task_id,"family":task.family,"failure_category":category,"operator":op,"seed":step.seed}
        try:
            child=mutate_bundle(parent,step,child_path)
            t,p=load_catalog(child_path);detail=validate_catalog_detailed(child_path)
            fp=content_fingerprint(t);lp=logical_fingerprint(t,p)
            if not detail.receipt.accepted:raise ValueError("child rejected by replay")
            collisions={x for x in (exact.get(fp),logical.get(lp)) if x is not None}
            if collisions:
                # Expanded hidden cases are a deliberate stronger evaluator for
                # the same public task. Replace only its own parent, never another.
                old=resolve_record(task.family,private.generation).blueprint.evaluator
                new=resolve_record(t.family,p.generation).blueprint.evaluator
                if (op!="expand_cases" or collisions!={entry.task_id} or
                    len(new.cases)<=len(old.cases) or fp!=entry.exact_fingerprint):
                    raise ValueError("duplicate child without increased private case coverage")
                del retained[entry.task_id];exact.pop(entry.exact_fingerprint,None);logical.pop(entry.logical_fingerprint,None)
                replaced+=1;expanded_cases+=len(new.cases)-len(old.cases)
                decision="replace_with_more_cases"
            else:
                added+=1;decision="add_unique_input"
            retained[child.task_id]=child_path;exact[fp]=child.task_id;logical[lp]=child.task_id
            report.update({"accepted":True,"child_task_id":child.task_id,"decision":decision,
                           "negative_controls_rejected":sum(not c.passed for c in detail.controls.values())})
        except ValueError as exc:
            if child_path.exists():child_path.rename(quarantine/child_path.name)
            report.update({"accepted":False,"reason":str(exc)})
        records.append(report)
    published=bool(added or replaced)
    if published:
        families={load_catalog(p)[0].family:"train" for p in retained.values()}
        publish(registry,target_version,tuple(retained.values()),split_map=families)
        verified=verify_snapshot(registry,target_version)
        diff=compare_versions(registry,source_version,target_version)
        after=[evaluate_bundle(p,baseline) for p in retained.values()]
    else:
        verified=None;diff=None;after=before
    def summary(rows):
        return {"attempted":len(rows),"full_pass":sum(bool(r["score"] and r["score"]["passed"]) for r in rows),
                "abstained":sum(r["status"]=="abstained" for r in rows)}
    result={"source_version":source_version,"target_version":target_version,"split":"train","published":published,
            "selection":"observable deterministic baseline failure category; no held-out evaluation queried",
            "candidates":records,"added_unique":added,"replaced_stronger_cases":replaced,"additional_private_cases":expanded_cases,
            "before":summary(before),"after":summary(after),"verification":verified,"diff":diff,
            "gate":"canonical validation, unique public/logical fingerprints or exact-parent hidden-case expansion; no agent improvement claim",
            "before_outcomes":before,"after_outcomes":after}
    (output/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return result
