"""Reproduce offline dataset quality and training research. No live model or protected data."""
import argparse,json
from pathlib import Path
from synthforge.document_families import DOCUMENT_FAMILIES
from synthforge.ai_families import AI_FAMILIES
from synthforge.suite import run_suite
from synthforge.catalog_validation import load_catalog,validate_catalog_detailed
from synthforge.mutation import MutationStep,mutate_bundle,compose_bundles
from synthforge.registry import publish,verify_snapshot
from synthforge.contamination import audit_splits
from synthforge.adversarial import run_reward_hacking
from synthforge.improvement import improve
from synthforge.training import prepare_training,load_prepared,training_preflight,low_rank_smoke

def save(path,value):path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf-8")
def main():
    p=argparse.ArgumentParser();p.add_argument("original_catalog",type=Path);p.add_argument("devops_catalog",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args();out=args.output;out.mkdir(parents=True,exist_ok=False)
    print("Generate and validate 80 document/AI roots",flush=True)
    suite=run_suite(out/"new_domains",DOCUMENT_FAMILIES+AI_FAMILIES,tuple(range(8)))
    if not suite["all_expected"]:raise RuntimeError("new-domain root rejection")
    roots={}
    for d in (args.original_catalog,args.devops_catalog,out/"new_domains/accepted"):
        for b in sorted(d.iterdir()):
            if not b.is_dir():continue
            t,e=load_catalog(b);roots[(t.family,e.generation.seed)]=b
    def root(f,seed=0):return roots[f,seed]
    print("Validate advanced mutations and cross-domain compositions",flush=True)
    mutations=out/"advanced_mutations";mutations.mkdir();advanced=[]
    for f in DOCUMENT_FAMILIES+AI_FAMILIES[:-1]:
        ops=["permute_inputs"]
        if f in (DOCUMENT_FAMILIES[0],DOCUMENT_FAMILIES[1],DOCUMENT_FAMILIES[2],DOCUMENT_FAMILIES[4],AI_FAMILIES[0]):ops+=["inject_distractor"]
        if f==DOCUMENT_FAMILIES[0]:ops+=["alternate_invoice_layout"]
        for op in ops:
            parent=root(f);dest=mutations/(f+"-"+op)
            # Fixed permutation seed chosen; if no change, record no-op honestly.
            try:t=mutate_bundle(parent,MutationStep(operator=op,seed=2026+len(advanced)),dest)
            except ValueError as e:
                advanced.append({"family":f,"operator":op,"accepted":False,"reason":str(e)});continue
            r=validate_catalog_detailed(dest)
            advanced.append({"family":f,"operator":op,"accepted":r.receipt.accepted,"task_id":t.task_id,
                             "negative_controls_rejected":sum(not c.passed for c in r.controls.values())})
    composed=out/"composed";composed.mkdir();pairs=[
        (DOCUMENT_FAMILIES[0],AI_FAMILIES[0]),(DOCUMENT_FAMILIES[1],AI_FAMILIES[1]),
        (DOCUMENT_FAMILIES[2],AI_FAMILIES[2]),(DOCUMENT_FAMILIES[4],AI_FAMILIES[3]),
        (DOCUMENT_FAMILIES[3],"devops.deployment_audit"),(AI_FAMILIES[3],"data.reconciliation_report")]
    comp=[];parents=set()
    for i,(left,right) in enumerate(pairs):
        a,b=root(left),root(right);parents.update((a,b))
        dest=composed/f"pair-{i:02d}";t=compose_bundles(a,b,dest);r=validate_catalog_detailed(dest)
        comp.append({"left":left,"right":right,"task_id":t.task_id,"accepted":r.receipt.accepted,
                     "negative_controls_rejected":sum(not c.passed for c in r.controls.values())})
    pilot_registry=out/"composition_registry"
    publish(pilot_registry,"0.26.0",tuple(sorted(parents))+tuple(sorted(composed.iterdir())))
    comp_registry=verify_snapshot(pilot_registry,"0.26.0")
    print("Run contamination controls and publish clean family-split registry",flush=True)
    invoice=root(DOCUMENT_FAMILIES[0]);sibling=root(DOCUMENT_FAMILIES[0],1)
    shuffled=mutations/(DOCUMENT_FAMILIES[0]+"-alternate_invoice_layout")
    contaminated=audit_splits({"train":[invoice],"evaluation":[invoice,sibling,shuffled,composed/"pair-00"]})
    assignments={
      "train":("analytics.duplicate_events","software.pagination","data.latest_record_dedup","devops.dependency_impact",
               DOCUMENT_FAMILIES[0],DOCUMENT_FAMILIES[1],AI_FAMILIES[0],AI_FAMILIES[4]),
      "validation":(DOCUMENT_FAMILIES[2],AI_FAMILIES[1],"software.discount_rounding"),
      "evaluation":(DOCUMENT_FAMILIES[4],DOCUMENT_FAMILIES[3],AI_FAMILIES[2],AI_FAMILIES[3],"devops.telemetry_regression")}
    grouped={split:[root(f,seed) for f in families for seed in (0,1)] for split,families in assignments.items()}
    clean=audit_splits(grouped)
    if not clean["accepted"]:raise RuntimeError("clean partition failed audit")
    split_registry=out/"split_registry"
    mapping={f:s for s,fs in assignments.items() for f in fs}
    publish(split_registry,"0.26.0",tuple(b for group in grouped.values() for b in group),split_map=mapping)
    split_verified=verify_snapshot(split_registry,"0.26.0")
    print("Run reward-hacking controls on every root family plus compositions",flush=True)
    reward=run_reward_hacking([b for (f,s),b in sorted(roots.items()) if s==0]+list(sorted(composed.iterdir())))
    print("Train-only feedback loop",flush=True)
    train_reg=out/"improvement_registry"
    train=[root(f) for f in assignments["train"]]
    publish(train_reg,"1.0",tuple(train),split_map={f:"train" for f in assignments["train"]})
    improvement=improve(train_reg,"1.0","1.1",out/"improvement",seed=2026,max_candidates=12)
    print("Prepare SFT files, run actual low-rank CPU smoke",flush=True)
    prepared=prepare_training(split_registry,"0.26.0",out/"prepared_training")
    load_prepared(out/"prepared_training")
    smoke=low_rank_smoke()
    save(out/"reward-testing.json",reward);save(out/"contamination-controls.json",contaminated)
    save(out/"contamination-clean.json",clean);save(out/"advanced-mutations.json",advanced)
    save(out/"compositions.json",comp);save(out/"low-rank-smoke.json",smoke)
    summary={"new_domains":{k:v for k,v in suite.items() if k!="runs"},
       "advanced_mutations":{"attempted":len(advanced),"accepted":sum(x["accepted"] for x in advanced),"controls_rejected":sum(x.get("negative_controls_rejected",0) for x in advanced),"runs":advanced},
       "compositions":{"count":len(comp),"accepted":sum(x["accepted"] for x in comp),"controls_rejected":sum(x["negative_controls_rejected"] for x in comp),"registry":comp_registry,"runs":comp},
       "contamination":{"clean":{k:v for k,v in clean.items() if k!="findings"},"injected":{k:v for k,v in contaminated.items() if k!="findings"},"split_registry":split_verified},
       "reward_testing":{k:v for k,v in reward.items() if k not in ("positives","negatives")},
       "improvement":{k:v for k,v in improvement.items() if k not in ("before_outcomes","after_outcomes")},
       "sft":{"records":{k:{x:y for x,y in v.items() if x not in ("task_ids",)} for k,v in prepared["records"].items()},
              "preflight":training_preflight(),"actual_llm_training_runs":0},
       "low_rank_smoke":{k:v for k,v in smoke.items() if k not in ("history","adapter")},
       "live_provider_calls":0,"live_docker_runs":0}
    save(out/"summary.json",summary);print(json.dumps(summary,indent=2,allow_nan=False),flush=True)
if __name__=="__main__":main()
