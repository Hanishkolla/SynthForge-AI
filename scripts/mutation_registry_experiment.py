"""Reproduce the mutation and registry experiment from a validated catalog dataset."""
import argparse
import json
from pathlib import Path
from synthforge.agents import BaselineAgent, select_bundles, run_evaluation
from synthforge.catalog_validation import load_catalog, validate_catalog_detailed
from synthforge.mutation import MutationStep, mutate_bundle
from synthforge.registry import publish, verify_snapshot, compare_versions, rollback, registry_status
from synthforge.docker_runner import preflight, docker_plan

def main():
    p=argparse.ArgumentParser()
    p.add_argument("dataset",type=Path);p.add_argument("output",type=Path)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    accepted=args.output/"mutations";accepted.mkdir()
    roots=select_bundles(args.dataset)
    results=[];children={}
    for i,root in enumerate(roots):
        task,_=load_catalog(root)
        ops=["reseed","context_variant","tighten_budget"]
        if task.expected_output.kind=="sql_rows":ops.append("shuffle_rows")
        if task.expected_output.kind=="file_state":ops.append("expand_cases")
        # All 16 families, all applicable operators.
        for j,op in enumerate(ops):
            out=accepted/(task.family+"-"+op)
            try:
                child=mutate_bundle(root,MutationStep(operator=op,seed=2026+i*7+j),out)
            except ValueError as e:
                results.append({"family":task.family,"operator":op,"accepted":False,"reason":str(e)})
                continue
            r=validate_catalog_detailed(out)
            if not r.receipt.accepted:raise RuntimeError("accepted mutation failed replay")
            results.append({"family":task.family,"operator":op,"accepted":True,
                            "parent":task.task_id,"child":child.task_id,
                            "controls_rejected":sum(not c.passed for c in r.controls.values())})
            if op=="reseed":children[task.family]=out
    reg=args.output/"registry"
    chosen=roots[:4]
    publish(reg,"1.0",tuple(chosen))
    first=load_catalog(chosen[0])[0].family
    publish(reg,"1.1",(children[first],*chosen[1:]))
    versions=[verify_snapshot(reg,v) for v in ("1.0","1.1")]
    diff=compare_versions(reg,"1.0","1.1")
    rollback(reg,"1.0")
    report={"mutation_attempted":len(results),"mutation_accepted":sum(r["accepted"] for r in results),
          "mutation_rejected":sum(not r["accepted"] for r in results),
          "negative_controls_rejected":sum(r.get("controls_rejected",0) for r in results),
          "mutations":results,"registry":{"verified":versions,"diff":diff,"after_rollback":registry_status(reg)},
          "baseline":run_evaluation(roots,BaselineAgent()),"docker":{"preflight":preflight(),"plan":docker_plan()},
          "provider_live_calls":0,"provider_tests":"mock HTTP fixtures only"}
    (args.output/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("mutations","baseline","docker")},indent=2))
if __name__=="__main__":main()
