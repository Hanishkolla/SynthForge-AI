"""Measured diversity and rubric-based realism proxies, without expert/model claims."""
from __future__ import annotations
from collections import Counter
import math
import random
import re
from itertools import combinations
from pathlib import Path
from .catalog_validation import load_catalog, validate_catalog, content_fingerprint
from .registry import logical_fingerprint
from .contracts import digest_model

def entropy(counts: dict) -> dict:
    total=sum(counts.values())
    h=-sum((n/total)*math.log2(n/total) for n in counts.values() if n) if total else 0.0
    k=sum(n>0 for n in counts.values())
    return {"bits":max(0.0,h),"normalized_observed_categories":h/math.log2(k) if k>1 else 0.0}

def vectors(texts: list[str]) -> list[dict]:
    """Sparse lexical TF-IDF; deliberately not a semantic embedding model."""
    docs=[Counter(re.findall(r"[a-z0-9]+",text.lower())) for text in texts]
    df=Counter(w for doc in docs for w in doc)
    result=[]
    for doc in docs:
        weights={w:(1+math.log(v))*(math.log((1+len(docs))/(1+df[w]))+1) for w,v in doc.items()}
        norm=math.sqrt(sum(v*v for v in weights.values()))
        result.append({w:v/norm for w,v in weights.items()} if norm else {})
    return result

def pair_indices(n: int, cap: int, seed: int) -> list[tuple[int,int]]:
    if n<2:return []
    count=n*(n-1)//2
    if count<=cap:return list(combinations(range(n),2))
    # Uniform sampling without enumerating the entire quadratic pair set.
    rng=random.Random(seed);pairs=set()
    while len(pairs)<cap:
        a,b=sorted(rng.sample(range(n),2));pairs.add((a,b))
    return sorted(pairs)

def similarity_report(v: list[dict], pairs, families):
    cos=[max(-1.0,min(1.0,sum(weight*v[j].get(w,0) for w,weight in v[i].items()))) for i,j in pairs]
    cross=[x for x,(i,j) in zip(cos,pairs) if families[i]!=families[j]]
    threshold=.9
    return {"sampled_pairs":len(cos),"mean_cosine_distance":sum(1-x for x in cos)/len(cos) if cos else None,
            "near_duplicate_threshold_cosine":threshold,
            "near_duplicate_pairs":sum(x>=threshold for x in cos),
            "near_duplicate_fraction_sampled":sum(x>=threshold for x in cos)/len(cos) if cos else None,
            "cross_family_pairs":len(cross),
            "cross_family_near_duplicates":sum(x>=threshold for x in cross)}

def external_vectors(embedding: dict, task_ids: list[str]):
    """Optional user-supplied embeddings; validate coverage and numeric dimensions."""
    if (set(embedding)!={"model","vectors"} or not isinstance(embedding["model"],str)
        or not embedding["model"].strip() or not isinstance(embedding["vectors"],dict)
        or set(embedding["vectors"])!=set(task_ids)):
        raise ValueError("embedding metadata/coverage mismatch")
    dim=None;result=[]
    for ident in task_ids:
        v=embedding["vectors"][ident]
        if not isinstance(v,list) or not 1<=len(v)<=8192 or (dim is not None and len(v)!=dim):
            raise ValueError("embedding dimensions mismatch")
        if any(type(n) not in (int,float) or not math.isfinite(n) for n in v):
            raise ValueError("invalid embedding vector")
        dim=len(v);norm=math.hypot(*v)
        if not norm or not math.isfinite(norm):raise ValueError("invalid embedding norm")
        result.append({i:n/norm for i,n in enumerate(v)})
    return result

def expert_summary(reviews: list[dict], ids: set[str]):
    """External human review rubric. Never fabricate expert scores."""
    dimensions=("workflow","artifacts","constraints","domain_correctness")
    reviewers=set();seen=set();totals=Counter()
    for r in reviews:
        if (set(r)!={"task_id","reviewer","ratings"} or r["task_id"] not in ids
            or not isinstance(r["reviewer"],str) or not r["reviewer"].strip()
            or not isinstance(r["ratings"],dict) or set(r["ratings"])!=set(dimensions)
            or any(type(v) is not int or not 1<=v<=5 for v in r["ratings"].values())):
            raise ValueError("invalid external review rubric")
        key=(r["task_id"],r["reviewer"])
        if key in seen:raise ValueError("duplicate reviewer/task")
        seen.add(key);reviewers.add(r["reviewer"]);totals.update(r["ratings"])
    return {"reviews_supplied":len(reviews),"tasks_reviewed":len({k[0] for k in seen}),
            "distinct_reviewer_labels":len(reviewers),
            "mean_ratings":{k:totals[k]/len(reviews) for k in dimensions} if reviews else None,
            "scope":"externally supplied unverified reviewer labels; no expert validation inferred"}

def measure(bundles: list[Path], *, seed=42, pair_cap=5000, embeddings=None, reviews=None) -> dict:
    if not 1<=len(bundles)<=1000 or not 1<=pair_cap<=100_000:
        raise ValueError("metric sample bounds")
    items=[];rejected=0
    for bundle in bundles:
        if not validate_catalog(bundle).accepted:
            rejected+=1;continue
        task,private=load_catalog(bundle)
        items.append((task,private))
    if not items:raise ValueError("no accepted metric tasks")
    items.sort(key=lambda x:x[0].task_id)
    tasks=[t for t,_ in items];ids=[t.task_id for t in tasks]
    domains=Counter(t.domain for t in tasks);families=Counter(t.family for t in tasks)
    # A skill proxy uses declared subdomain and tool names, not inferred mastery.
    skills=Counter(s for t in tasks for s in {t.subdomain,*[tool.name for tool in t.available_tools]})
    structures=Counter((t.expected_output.kind,tuple(sorted(a.role for a in t.artifacts)),tuple(sorted(tool.name for tool in t.available_tools))) for t in tasks)
    exact=[content_fingerprint(t) for t in tasks];logical=[logical_fingerprint(t,p) for t,p in items]
    tfidf=vectors([t.professional_context+" "+t.instructions for t in tasks])
    pairs=pair_indices(len(tasks),pair_cap,seed)
    labels=[t.family for t in tasks]
    # Observable completeness checks, not a calibrated measure of real-world realism.
    checks={"context_present":sum(bool(t.professional_context.strip()) for t in tasks),
            "input_artifacts_present":sum(any(a.role in ("input","environment") for a in t.artifacts) for t in tasks),
            "explicit_constraints":sum(bool(t.constraints) for t in tasks),
            "explicit_output_contract":sum(bool(t.expected_output.description.strip()) for t in tasks),
            "canonical_executable_validation_passed":len(tasks)}
    return {"input_bundles":len(bundles),"accepted_bundles":len(tasks),"rejected_bundles":rejected,
            "dataset_public_sha256s":sorted(digest_model(t) for t in tasks),
            "domain_counts":dict(domains),"domain_coverage_of_six":len(domains)/6,
            "family_counts":dict(families),"domain_entropy":entropy(domains),"family_entropy":entropy(families),
            "declared_skill_proxy_counts":dict(skills),
            "structural_signatures":len(structures),"structural_entropy":entropy(structures),
            "exact_duplicate_excess":len(tasks)-len(set(exact)),
            "logical_duplicate_excess":len(tasks)-len(set(logical)),
            "exact_duplicate_fraction":(len(tasks)-len(set(exact)))/len(tasks),
            "lexical_similarity":similarity_report(tfidf,pairs,labels),
            "pair_sampling":{"seed":seed,"cap":pair_cap,"possible_pairs":len(tasks)*(len(tasks)-1)//2},
            "semantic_embedding_similarity":({"model":embeddings["model"],"source":"externally supplied vectors",
                **similarity_report(external_vectors(embeddings,ids),pairs,labels)} if embeddings is not None else None),
            "realism_proxies":{"denominator":len(tasks),"check_counts":checks,
                "scope":"structural workflow-completeness proxies; do not demonstrate realism"},
            "external_review":expert_summary(reviews or [],set(ids)),
            "learnability":None}

def mutation_pair_diagnostics(roots:list[Path],children:list[Path]) -> dict:
    """Matched parent/child novelty using one shared lexical feature space."""
    records={}
    root_ids=set()
    for p in roots+children:
        if not validate_catalog(p).accepted:raise ValueError("unaccepted mutation metric bundle")
        t,e=load_catalog(p)
        if t.task_id in records:raise ValueError("duplicate mutation metric task ID")
        records[t.task_id]=(t,e)
        if p in roots:root_ids.add(t.task_id)
    ordered=sorted(records)
    by_id={ident:i for i,ident in enumerate(ordered)}
    shared=vectors([records[i][0].professional_context+" "+records[i][0].instructions for i in ordered])
    groups={}
    missing=0
    for ident,(t,e) in records.items():
        if ident in root_ids:continue
        parents=e.lineage.parent_task_ids
        if len(parents)!=1 or parents[0] not in records:
            missing+=1;continue
        pt,pe=records[parents[0]]
        a,b=shared[by_id[parents[0]]],shared[by_id[ident]]
        cos=max(-1,min(1,sum(v*b.get(k,0) for k,v in a.items())))
        op=e.lineage.mutations[-1].operator
        g=groups.setdefault(op,{"matched_pairs":0,"exact_public_signature_changed":0,"logical_signature_changed":0,"distances":[]})
        g["matched_pairs"]+=1
        g["exact_public_signature_changed"]+=content_fingerprint(pt)!=content_fingerprint(t)
        g["logical_signature_changed"]+=logical_fingerprint(pt,pe)!=logical_fingerprint(t,e)
        g["distances"].append(1-cos)
    return {"matched_pairs":sum(g["matched_pairs"] for g in groups.values()),"missing_parent":missing,
            "by_operator":{op:{**{k:v for k,v in g.items() if k!="distances"},
                               "mean_shared_tfidf_cosine_distance":sum(g["distances"])/len(g["distances"])}
                           for op,g in sorted(groups.items())},
            "scope":"matched immediate parent/child public signatures and one shared lexical space, not semantic novelty"}
