"""Executable policy stress experiments on distinct held-out roots and paired variants."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
from .agents import evaluate_bundle
from .benchmark import controls_spec,make_agent,paired_compare,_summary
from .catalog import generate_family
from .catalog_validation import load_catalog,validate_catalog,content_fingerprint
from .contamination import registry_splits,audit_splits
from .registry import logical_fingerprint
from .mutation import MutationStep,mutate_bundle

def generalization_experiment(registry:Path,version:str,output:Path,*,seed_start=1000):
    grouped=registry_splits(registry,version);audit=audit_splits(grouped)
    if not audit["accepted"] or set(grouped)!={"train","validation","evaluation"}:raise ValueError("requires clean family-disjoint registry")
    output.mkdir(parents=True,exist_ok=False)
    (output/"seen_seeds").mkdir();(output/"budget_shift").mkdir()
    known_ids=set();exact=set();logical=set()
    for p in sum(grouped.values(),[]):
        t,e=load_catalog(p);known_ids.add(t.task_id);exact.add(content_fingerprint(t));logical.add(logical_fingerprint(t,e))
    train_families=sorted({load_catalog(p)[0].family for p in grouped["train"]})
    fresh=[];rejected=[]
    for family in train_families:
        admitted=0
        for seed in range(seed_start,seed_start+12):
            if admitted==2:break
            p=output/"seen_seeds"/f"{family}-{seed}"
            generate_family(family,seed,p)
            t,e=load_catalog(p);f=content_fingerprint(t);l=logical_fingerprint(t,e)
            if not validate_catalog(p).accepted or t.task_id in known_ids or f in exact or l in logical:
                import shutil
                shutil.rmtree(p);rejected.append({"family":family,"seed":seed});continue
            known_ids.add(t.task_id);exact.add(f);logical.add(l);fresh.append(p);admitted+=1
        if admitted!=2:raise ValueError("could not obtain distinct held-out seeds")
    held=sorted(grouped["evaluation"])
    shifted=[];pairs={}
    for p in held:
        t,_=load_catalog(p);dest=output/"budget_shift"/t.task_id
        mutate_bundle(p,MutationStep(operator="tighten_budget",seed=seed_start),dest)
        if not validate_catalog(dest).accepted:raise ValueError("invalid budget variant")
        child,_=load_catalog(dest);pairs[t.task_id]=child.task_id;shifted.append(dest)
    policies=controls_spec().agents;records={}
    for group,paths in (("seen_family_new_seed",fresh),("unseen_family",held),("unseen_family_tighter_budget",shifted)):
        records[group]={a.name:[evaluate_bundle(p,make_agent(a,allow_network=False,image=controls_spec().docker_image)) for p in paths] for a in policies}
    comparisons={}
    for a in policies:
        left=records["unseen_family"][a.name];by_child={r["task_id"]:r for r in records["unseen_family_tighter_budget"][a.name]}
        aligned=[dict(by_child[pairs[r["task_id"]]],task_id=r["task_id"]) for r in left]
        comparisons[a.name]=paired_compare(left,aligned,reps=1000)
    return {"kind":"deterministic_policy_generalization","split_audit":audit,"train_families":train_families,
            "novel_seed_rejections":rejected,"pairs":pairs,
            "groups":{g:{"n":len(next(iter(a.values()))),"family_counts":dict(Counter(r["family"] for r in next(iter(a.values())))),
                           "agents":{n:_summary(v) for n,v in a.items()}} for g,a in records.items()},
            "paired_constraint_shift":comparisons,"outcomes":records,
            "scope":"fixed hand-written policies, no fitting; seen/unseen families have different composition, not a causal comparison; paired tightened budgets reuse parents; no unseen execution environment or LLM generalization claim"}
