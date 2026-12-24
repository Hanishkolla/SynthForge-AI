"""Cross-split contamination audit using canonical public evidence and ancestry.

Hard blockers are identity, family, ancestry, exact or logical input duplication.
Lexical and externally supplied embedding similarities are review flags only.
"""
from __future__ import annotations
from collections import Counter
import hashlib
import json
from itertools import combinations
from pathlib import Path
from .catalog_validation import load_catalog,validate_catalog,content_fingerprint
from .contracts import GenerationRecord,canonical_json
from .mutation import resolve_record,resolve_variant,recipe_from_record
from .quality_metrics import vectors,external_vectors
from .registry import logical_fingerprint,read_snapshot,verify_snapshot

def ancestry(family,record):
    """Transitive ancestry reconstructed from trusted recipes, including own ID."""
    variant=resolve_record(family,record)
    ids={variant.task_id};families={family}
    if record.method=="composition":
        for parent in record.parameters["parents"]:
            r=GenerationRecord.model_validate_json(json.dumps(parent["generation"],allow_nan=False))
            pids,pfamilies=ancestry(parent["family"],r);ids.update(pids);families.update(pfamilies)
    else:
        steps=recipe_from_record(record)
        for i in range(len(steps)):
            ids.add(resolve_variant(family,record.seed,steps[:i]).task_id)
    return ids,families

def _input_set(task):
    # Whole input evidence signature independent of family, not single ubiquitous
    # README/starter/NOTE files. Binary SQLite and CSV exports are both included.
    files=sorted((a.path,a.sha256) for a in task.artifacts if a.role=="input" or a.media_type=="application/vnd.sqlite3")
    return hashlib.sha256(canonical_json(files)).hexdigest() if files else None

def audit_splits(split_bundles:dict[str,list[Path]],*,lexical_threshold=.9,embeddings=None,semantic_threshold=.95,max_findings=5000)->dict:
    if not 2<=len(split_bundles)<=3 or not set(split_bundles)<={"train","validation","evaluation"} or any(not paths for paths in split_bundles.values()):
        raise ValueError("audit needs 2–3 nonempty train/validation/evaluation splits")
    if not 0<=lexical_threshold<=1 or not 0<=semantic_threshold<=1 or not 1<=max_findings<=100_000:
        raise ValueError("invalid contamination thresholds")
    if sum(map(len,split_bundles.values()))>1000:raise ValueError("audit task bound")
    entries=[]
    for split,paths in sorted(split_bundles.items()):
        for p in paths:
            if not validate_catalog(p).accepted:raise ValueError("unaccepted split bundle")
            task,private=load_catalog(p);ids,families=ancestry(task.family,private.generation)
            entries.append((split,task,private,ids,families,content_fingerprint(task),logical_fingerprint(task,private),_input_set(task)))
    entries.sort(key=lambda x:(x[0],x[1].task_id))
    lexical=vectors([t.professional_context+" "+t.instructions for _,t,*_ in entries])
    semantic=external_vectors(embeddings,[e[1].task_id for e in entries]) if embeddings is not None else None
    counts=Counter();findings=[];checked=0;blocked_pairs=0;review_pairs=0;flagged_union=0
    for i,j in combinations(range(len(entries)),2):
        a,b=entries[i],entries[j]
        if a[0]==b[0]:continue
        checked+=1;block=[];warn=[]
        if a[1].task_id==b[1].task_id:block.append("same_task")
        if a[4]&b[4]:block.append("family_or_ancestor_family_overlap")
        if a[3]&b[3]:block.append("shared_ancestry")
        if a[5]==b[5]:block.append("exact_public_signature")
        if a[6]==b[6]:block.append("logical_signature")
        if a[7] is not None and a[7]==b[7]:block.append("same_complete_input_artifacts")
        cosine=max(-1,min(1,sum(v*lexical[j].get(k,0) for k,v in lexical[i].items())))
        if cosine>=lexical_threshold:warn.append("lexical_similarity")
        sem=None
        if semantic is not None:
            sem=max(-1,min(1,sum(v*semantic[j].get(k,0) for k,v in semantic[i].items())))
            if sem>=semantic_threshold:warn.append("external_embedding_similarity")
        if block:blocked_pairs+=1
        if warn:review_pairs+=1
        counts.update(block+warn)
        if block or warn:flagged_union+=1
        if (block or warn) and len(findings)<max_findings:
            findings.append({"left_task_id":a[1].task_id,"right_task_id":b[1].task_id,"left_split":a[0],"right_split":b[0],
                "left_family":a[1].family,"right_family":b[1].family,"blockers":block,"review_flags":warn,
                "lexical_cosine":cosine,"embedding_cosine":sem})
    # Count duplicate membership within a split separately, not silently accept repeated tasks.
    within_duplicates=sum(len(g)-len({e[1].task_id for e in g}) for s in split_bundles
                          for g in [[e for e in entries if e[0]==s]])
    return {"split_counts":{s:len(p) for s,p in split_bundles.items()},"cross_split_pairs_checked":checked,
            "blocked_pairs":blocked_pairs,"review_flagged_pairs":review_pairs,"within_split_duplicate_tasks":within_duplicates,
            "counts":dict(counts),"findings":findings,"findings_truncated":flagged_union>len(findings),
            "accepted":blocked_pairs==0 and within_duplicates==0,
            "lexical_threshold":lexical_threshold,"external_embedding_model":embeddings["model"] if embeddings is not None else None,
            "scope":"all cross-split pairs; structural/lineage blockers and lexical/external-vector review flags, not proof of zero contamination"}

def registry_splits(root:Path,version:str)->dict[str,list[Path]]:
    verify_snapshot(root,version)
    snapshot=read_snapshot(root,version)
    grouped={}
    for entry in snapshot.entries:
        grouped.setdefault(entry.split,[]).append(root/"objects"/entry.object_id/"bundle")
    return grouped
