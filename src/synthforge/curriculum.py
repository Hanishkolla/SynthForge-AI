"""Equal-budget CPU curriculum experiment on public instruction routing.

This is supervised output-format classification, not language-model task solving.
"""
from __future__ import annotations
import hashlib
import math
import random
import re
from collections import Counter
from pathlib import Path
from .training import load_prepared
from .contracts import canonical_json

KINDS=("sql_rows","structured_json","file_state")

def epoch_order(difficulties,seed,mode):
    if mode not in ("random","easy_to_hard","hard_to_easy"):raise ValueError("unknown schedule")
    order=list(range(len(difficulties)))
    random.Random(seed).shuffle(order)
    if mode!="random":order.sort(key=lambda i:difficulties[i],reverse=mode=="hard_to_easy")
    return order

def _example(row):
    import json
    task=json.loads(row["messages"][1]["content"])["task"]
    # Do not include family, IDs, expected output, private answers, tools or split.
    words=re.findall(r"[a-z0-9]+",(task["professional_context"]+" "+task["instructions"]).lower())
    counts=Counter(int.from_bytes(hashlib.sha256(w.encode()).digest()[:4],"big")%256 for w in words)
    norm=math.sqrt(sum(v*v for v in counts.values())) or 1
    return ({k:v/norm for k,v in counts.items()}|{256:1.0},KINDS.index(task["expected_output"]["kind"]),row["difficulty"],row["task_id"])

def _predict(weights,x):
    logits=[sum(w[j]*v for j,v in x.items()) for w in weights]
    peak=max(logits);p=[math.exp(v-peak) for v in logits];total=sum(p)
    return [v/total for v in p]

def _metrics(w,items):
    pairs=[(_predict(w,x),y) for x,y,_,_ in items]
    hits=sum(max(range(len(KINDS)),key=lambda i:p[i])==y for p,y in pairs)
    return {"n":len(items),"correct":hits,"accuracy":hits/len(items),
            "cross_entropy":-sum(math.log(max(p[y],1e-15)) for p,y in pairs)/len(items)}

def curriculum_experiment(prepared:Path,*,seeds=(11,23,42,71,97),epochs=5,lr=.3):
    if not 1<=epochs<=100 or not 0<lr<=1 or not 1<=len(seeds)<=20 or len(set(seeds))!=len(seeds):
        raise ValueError("curriculum bounds")
    manifest,rows=load_prepared(prepared)
    examples={k:[_example(r) for r in v] for k,v in rows.items()}
    train=examples["train"]
    if len({e[1] for e in train})<2:raise ValueError("training needs multiple output classes")
    runs=[]
    for seed in seeds:
        for mode in ("random","easy_to_hard","hard_to_easy"):
            rng=random.Random(seed)
            w=[[rng.uniform(-.01,.01) for _ in range(257)] for _ in KINDS]
            initial=hashlib.sha256(canonical_json(w)).hexdigest()
            before=_metrics(w,examples["validation"]);history=[];orders=[]
            for epoch in range(epochs):
                order=epoch_order([e[2] for e in train],seed+epoch,mode)
                orders.append([train[i][3] for i in order])
                for i in order:
                    x,y,_,_=train[i];p=_predict(w,x)
                    for c in range(len(KINDS)):
                        grad=p[c]-(c==y)
                        for j,v in x.items():w[c][j]-=lr*grad*v
                history.append({"epoch":epoch+1,"train":_metrics(w,train),"validation":_metrics(w,examples["validation"])})
            runs.append({"seed":seed,"schedule":mode,"initial_sha256":initial,"updates":epochs*len(train),
                         "order_task_ids":orders,"before_validation":before,"history":history,
                         "evaluation":_metrics(w,examples["evaluation"]),"weights_sha256":hashlib.sha256(canonical_json(w)).hexdigest()})
    def summarize(mode):
        r=[r for r in runs if r["schedule"]==mode];a=[x["evaluation"]["accuracy"] for x in r]
        return {"mean_heldout_accuracy":sum(a)/len(a),"min":min(a),"max":max(a),"replicates":len(a)}
    return {"kind":"cpu_instruction_routing_curriculum","dataset_version":manifest["dataset_version"],
            "counts":{s:len(v) for s,v in examples.items()},"epochs":epochs,"learning_rate":lr,
            "labels":list(KINDS),"runs":runs,"summary":{m:summarize(m) for m in ("random","easy_to_hard","hard_to_easy")},
            "scope":"equal-budget CPU softmax routing proxy; label from public output contract, features only instruction/context; held-out families, not executable task solving or LLM training; seeds share the same small dataset"}
