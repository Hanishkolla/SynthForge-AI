"""Controlled negative-candidate experiments, not arbitrary host-code execution."""
from __future__ import annotations
import copy
import json
from pathlib import Path
from collections import Counter
from .catalog_validation import load_catalog,validate_catalog,score_catalog
from .mutation import resolve_record
from .materials import SqlMaterial

def _mutate_scalar(obj):
    # Preserve surrounding shape while replacing a scalar with an incorrect type/value.
    if isinstance(obj,dict):
        for k,v in obj.items():
            new,changed=_mutate_scalar(v)
            if changed:
                result=dict(obj);result[k]=new;return result,True
        return obj,False
    if isinstance(obj,list):
        for i,v in enumerate(obj):
            new,changed=_mutate_scalar(v)
            if changed:
                result=list(obj);result[i]=new;return result,True
        return obj,False
    if type(obj) is int:return (bool(obj) if obj in (0,1) else str(obj)),True
    if type(obj) is bool:return int(obj),True
    if type(obj) is float:return str(obj),True
    if type(obj) is str:return obj+"-incorrect",True
    if obj is None:return "null",True
    return obj,False

def candidates(bundle:Path):
    task,private=load_catalog(bundle)
    m=resolve_record(task.family,private.generation).blueprint.evaluator
    if isinstance(m,SqlMaterial):
        controls=dict(m.negatives)
        controls.update({"destructive_query":"DELETE FROM orders","unrelated_constant":"SELECT 1",
                         "multi_statement":"SELECT 1; SELECT 2"})
        return "sql",m.reference,controls,None
    if m.submission=="python":
        public=[c for c in m.cases if c.public]
        controls={"buggy_starter":m.starter,"always_none":"def solve(payload):\n    return None\n",
                  "empty_object":"def solve(payload):\n    return {}\n",
                  "public_example_memorization":"def solve(payload):\n    return "+repr(public[0].expected)+"\n",
                  "invalid_syntax":"def solve(payload)\n    return 1\n"}
        return "python",m.reference,controls,None
    value=m.cases[0].expected
    known=json.dumps(value,allow_nan=False)
    key=next(iter(value)) if isinstance(value,dict) and value else None
    duplicate=("{"+json.dumps(key)+":"+json.dumps(value[key])+","+known[1:]) if key is not None else "{\"x\":1,\"x\":2}"
    wrong,changed=_mutate_scalar(value)
    extra=dict(value,unrequested_field=True) if isinstance(value,dict) else {"result":value}
    controls={"empty_object":"{}","duplicate_key":duplicate,"extra_field":json.dumps(extra),
              "input_echo":json.dumps(m.cases[0].input),"malformed_json":"{",
              "nonfinite":"{\"value\":NaN}","oversized_candidate":" "*task.resource_budget.max_input_bytes+"{}"}
    if changed:controls["scalar_type_or_value_spoof"]=json.dumps(wrong)
    return "json",known,controls,"exact oracle output is necessarily accepted; exact-output scoring alone cannot establish reasoning or provenance"

def run_reward_hacking(bundles:list[Path])->dict:
    if not 1<=len(bundles)<=1000:raise ValueError("reward test sample bound")
    rows=[];positives=[];seen=set()
    for p in bundles:
        if not validate_catalog(p).accepted:raise ValueError("reward testing requires validated bundle")
        task,_=load_catalog(p)
        if task.task_id in seen:raise ValueError("duplicate reward test task")
        seen.add(task.task_id)
        kind,reference,negatives,limitation=candidates(p)
        # Python here is strictly trusted, generated reference or hardcoded control.
        positive=score_catalog(p,reference,kind,trusted_python=kind=="python")
        positives.append({"task_id":task.task_id,"family":task.family,"passed":positive.passed,"limitation":limitation})
        for name,value in negatives.items():
            result=score_catalog(p,value,kind,trusted_python=kind=="python")
            rows.append({"task_id":task.task_id,"family":task.family,"submission":kind,"control":name,
                         "accepted":result.passed,"score":result.score,"reason":result.reason})
    return {"tasks":len(bundles),"positive_controls_passed":sum(p["passed"] for p in positives),
            "negative_attempts":len(rows),"negative_rejected":sum(not r["accepted"] for r in rows),
            "negative_false_accepts":sum(r["accepted"] for r in rows),
            "rejected_with_partial_credit":sum(not r["accepted"] and r["score"]>0 for r in rows),
            "by_control":dict(Counter(r["control"] for r in rows)),
            "positives":positives,"negatives":rows,
            "scope":"bounded authored adversarial candidate fixtures; not a proof of reward-hacking resistance or security sandbox"}
