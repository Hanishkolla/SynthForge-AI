"""Matched deliberately disabled-component experiments using known controls."""
from __future__ import annotations
import shutil
from dataclasses import replace
from pathlib import Path
from .catalog_validation import load_catalog,validate_catalog,content_fingerprint
from .registry import logical_fingerprint
from .mutation import resolve_record,mutate_bundle,MutationStep
from .general_scoring import score_python
from .materials import PythonMaterial

def ablation_experiment(roots:list[Path],output:Path,*,seed=2030):
    if not 1<=len(roots)<=40:raise ValueError("ablation sample bounds")
    output.mkdir(parents=True,exist_ok=False)
    (output/"corrupt").mkdir();(output/"variants").mkdir()
    filter_rows=[];mutation_rows=[];hidden_rows=[]
    for i,p in enumerate(roots):
        if not validate_catalog(p).accepted:raise ValueError("ablation roots must be valid")
        t,e=load_catalog(p)
        corrupt=output/"corrupt"/t.task_id;shutil.copytree(p,corrupt)
        # Author deliberately corrupted artifact, never execute it.
        artifact=next(a for a in t.artifacts if a.media_type.startswith("text/") or a.media_type=="application/json")
        with (corrupt/"public"/artifact.path).open("ab") as f:f.write(b"\nSYNTHFORGE_CORRUPTION_CONTROL")
        filter_rows.append({"task_id":t.task_id,"valid_accepted":validate_catalog(p).accepted,
                            "corrupt_accepted":validate_catalog(corrupt).accepted})
        dest=output/"variants"/t.task_id
        try:
            mutate_bundle(p,MutationStep(operator="reseed",seed=seed+i),dest)
            c,ce=load_catalog(dest)
            mutation_rows.append({"parent":t.task_id,"child":c.task_id,"accepted":validate_catalog(dest).accepted,
                "new_exact_content":content_fingerprint(c)!=content_fingerprint(t),
                "new_logical_content":logical_fingerprint(c,ce)!=logical_fingerprint(t,e)})
        except ValueError as err:mutation_rows.append({"parent":t.task_id,"accepted":False,"reason":str(err)})
        m=resolve_record(t.family,e.generation).blueprint.evaluator
        if isinstance(m,PythonMaterial) and m.submission=="python":
            public=[c for c in m.cases if c.public]
            # Wrong candidate memorizes all disclosed public examples, defaulting to None.
            source="def solve(payload):\n"
            for c in public:source+=f"    if payload == {c.input!r}: return {c.expected!r}\n"
            source+="    return None\n"
            public_score=score_python(source,replace(m,cases=tuple(public)),t.resource_budget,trusted=True)
            full=score_python(source,m,t.resource_budget,trusted=True)
            hidden_rows.append({"task_id":t.task_id,"public_only_pass":public_score.passed,"full_pass":full.passed,
                                "public_cases":len(public),"total_cases":len(m.cases)})
    n=len(roots)
    return {"kind":"matched_component_ablation","n_roots":n,
            "validation_gate":{"without_gate_admitted":2*n,"without_gate_bad_admitted":n,
                "with_gate_admitted":sum(r["valid_accepted"]+r["corrupt_accepted"] for r in filter_rows),
                "with_gate_bad_admitted":sum(r["corrupt_accepted"] for r in filter_rows),"rows":filter_rows},
            "mutation":{"without_mutation_new_exact_content":0,"with_mutation_accepted":sum(r["accepted"] for r in mutation_rows),
                        "with_mutation_new_exact_content":sum(r["accepted"] and r.get("new_exact_content",False) for r in mutation_rows),
                        "with_mutation_new_logical_content":sum(r["accepted"] and r.get("new_logical_content",False) for r in mutation_rows),"rows":mutation_rows},
            "hidden_cases":{"n":len(hidden_rows),"public_only_wrong_pass":sum(r["public_only_pass"] for r in hidden_rows),
                            "full_wrong_pass":sum(r["full_pass"] for r in hidden_rows),"rows":hidden_rows},
            "scope":"controlled matched corrupted-artifact/reseed/public-memorization fixtures; disabled gates are diagnostic only, never admitted to real registry; no model effect or production prevalence estimates"}
