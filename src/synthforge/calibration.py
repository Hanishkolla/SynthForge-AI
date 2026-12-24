"""Difficulty diagnostics and monotonic empirical pass-probability fit."""
from __future__ import annotations
from collections import defaultdict
import math

def wilson(success: int, n: int, z=1.96):
    if not n:return None
    if not 0<=success<=n:raise ValueError("invalid binomial counts")
    p=success/n;den=1+z*z/n
    center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,center-half),min(1,center+half)]

def eligible(row):
    """Abstention is noncompletion; infrastructure block is missing evidence."""
    if row["score"] is not None:return int(row["score"]["passed"])
    if row.get("reason") in ("network not authorized","API key missing","invalid or unavailable provider response"):return None
    if row["status"] in ("abstained","invalid_proposal"):return 0
    return None

def isotonic_counts(counts: dict[int,tuple[int,int]]) -> dict[int,float]:
    """Pooled adjacent violators enforcing nonincreasing pass likelihood."""
    blocks=[]
    for level,(success,n) in sorted(counts.items()):
        if not n:continue
        blocks.append(([level],success,n))
        while len(blocks)>1 and blocks[-2][1]/blocks[-2][2] < blocks[-1][1]/blocks[-1][2]:
            b=blocks.pop();a=blocks.pop()
            blocks.append((a[0]+b[0],a[1]+b[1],a[2]+b[2]))
    return {k:s/n for levels,s,n in blocks for k in levels}

def _counts(rows):
    groups=defaultdict(lambda:[0,0])
    for level,_,value in rows:
        groups[level][0]+=value;groups[level][1]+=1
    return {k:tuple(v) for k,v in groups.items()}

def _corr(a,b):
    if len(a)<2:return None
    ma=sum(a)/len(a);mb=sum(b)/len(b)
    den=math.sqrt(sum((x-ma)**2 for x in a)*sum((y-mb)**2 for y in b))
    return sum((x-ma)*(y-mb) for x,y in zip(a,b))/den if den else None

def calibrate(records: list[dict]) -> dict:
    if not records or len({r["agent"] for r in records})!=1:
        raise ValueError("calibration requires one agent and nonempty records")
    if len({r["task_id"] for r in records})!=len(records):
        raise ValueError("duplicate tasks in calibration")
    usable=[];excluded=0
    for r in records:
        level=r["declared_difficulty"]
        if type(level) is not int or not 1<=level<=5:raise ValueError("invalid difficulty")
        value=eligible(r)
        if value is None:excluded+=1
        else:usable.append((level,r["family"],value))
    counts=_counts(usable);fit=isotonic_counts(counts)
    groups=[]
    for level in range(1,6):
        s,n=counts.get(level,(0,0))
        groups.append({"heuristic_level":level,"observed_n":n,"fully_correct":s,
                       "pass_fraction":s/n if n else None,"wilson_95_naive":wilson(s,n),
                       "isotonic_pass_probability_in_sample":fit.get(level),
                       "distinct_families":len({f for l,f,_ in usable if l==level})})
    # Leave an entire family out, preventing siblings leaking across folds.
    errors=[];constant=[];missing=0
    for family in sorted({f for _,f,_ in usable}):
        train=[x for x in usable if x[1]!=family];test=[x for x in usable if x[1]==family]
        fitted=isotonic_counts(_counts(train))
        if not train:missing+=len(test);continue
        base=sum(v for _,_,v in train)/len(train)
        for level,_,v in test:
            if level not in fitted:missing+=1;continue
            errors.append((fitted[level]-v)**2);constant.append((base-v)**2)
    return {"agent":records[0]["agent"],"attempted":len(records),"usable_outcomes":len(usable),
            "excluded_infrastructure_or_unscored":excluded,
            "levels":groups,"difficulty_vs_pass_point_biserial":_corr([l for l,_,_ in usable],[v for _,_,v in usable]),
            "leave_family_out":{"predictions":len(errors),"missing_level_predictions":missing,
                "brier_score":sum(errors)/len(errors) if errors else None,
                "constant_base_rate_brier":sum(constant)/len(constant) if constant else None},
            "scope":"exploratory agent-specific calibration; original heuristic labels unchanged; Wilson intervals assume independent tasks, so sibling-derived uncertainty is understated",
            "learner_improvement":None}
