"""Reassemble verified historical and new bundles; retain IDs, no invented records."""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import time
from collections import Counter
from pathlib import Path
from synthforge.catalog_validation import load_catalog,validate_catalog,content_fingerprint
from synthforge.registry import logical_fingerprint
from synthforge.contracts import digest_model
from synthforge.validation import validate as validate_legacy
from synthforge.v2_bundle import validate_v2
from synthforge.exports import export_dataset,trajectory_export
from synthforge.mutation import materialize_record

def main():
    p=argparse.ArgumentParser();p.add_argument("runs",type=Path);p.add_argument("output",type=Path);args=p.parse_args()
    runs=args.runs;out=args.output;out.mkdir(parents=True,exist_ok=False)
    srcs=[("m7_roots","release-v0.7-catalog/accepted"),("m19_roots","release-v0.19-final/devops/accepted"),
          ("m12_mutations","release-v0.12-experiment/mutations"),("m26_roots","release-v0.26-verified/new_domains/accepted"),
          ("m26_mutations","release-v0.26-verified/advanced_mutations"),("m26_compositions","release-v0.26-verified/composed"),
          ("m26_improvements","release-v0.26-verified/improvement/accepted"),
          ("m28_new_seeds","release-v0.35/generalization/seen_seeds"),("m28_budget_shift","release-v0.35/generalization/budget_shift"),
          ("m29_reseed","release-v0.35/ablation/variants")]
    catalog=out/"catalog";catalog.mkdir();entries=[];exacts=set();logicals=set();timings=[];counts=Counter()
    for label,rel in srcs:
        for source in sorted((runs/rel).iterdir()):
            if not source.is_dir():continue
            start=time.perf_counter();t,e=load_catalog(source);receipt=validate_catalog(source)
            if not receipt.accepted:raise ValueError(f"failed {source}")
            timings.append((time.perf_counter()-start)*1000)
            dest=catalog/t.task_id
            if dest.exists():raise ValueError(f"unexpected repeated task ID {t.task_id}")
            shutil.copytree(source,dest);counts[label]+=1
            exact=content_fingerprint(t);logical=logical_fingerprint(t,e)
            exacts.add(exact);logicals.add(logical)
            entries.append({"task_id":t.task_id,"family":t.family,"domain":t.domain,"difficulty":t.difficulty.level,"origin":label,
                "public_sha256":digest_model(t),"private_sha256":digest_model(e),"parents":list(e.lineage.parent_task_ids),
                "exact_fingerprint":exact,"logical_fingerprint":logical})
        print(label,counts[label],flush=True)
    (out/"legacy").mkdir();legacy_count=0
    for src in sorted((runs/"release-v0.7-legacy-pilot").glob("task-*")):
        if not src.is_dir():continue
        receipt=validate_v2(src)
        if not receipt.accepted:raise ValueError("legacy validation rejected")
        shutil.copytree(src,out/"legacy"/src.name);legacy_count+=1
    entries.sort(key=lambda r:r["task_id"])
    sample=[];seen=set()
    for r in entries:
        if r["family"] not in seen:
            sample.append(r);seen.add(r["family"])
    # Re-materialize a deliberately chosen representative of each family and compare bytes.
    import tempfile
    replay=[]
    for r in sample:
        orig=catalog/r["task_id"];t,e=load_catalog(orig)
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"bundle";materialize_record(t.family,e.generation,target)
            a={p.relative_to(orig).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in orig.rglob("*") if p.is_file()}
            b={p.relative_to(target).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in target.rglob("*") if p.is_file()}
            replay.append({"task_id":t.task_id,"family":t.family,"all_files_identical":a==b,"files":len(a)})
    if not all(r["all_files_identical"] for r in replay):raise ValueError("replay mismatch")
    paths=[catalog/r["task_id"] for r in sample]
    exports={}
    for fmt in ("json","jsonl","csv","parquet","huggingface","instruction"):
        start=time.perf_counter();m=export_dataset(paths,out/"exports"/fmt,fmt)
        exports[fmt]={"records":m["records"],"elapsed_ms":round((time.perf_counter()-start)*1000,2),"sha256":m["sha256"]}
    trajectory=trajectory_export(json.loads((runs/"release-v0.35/generalization.json").read_text()))
    (out/"exports"/"trajectories.jsonl").write_text("".join(json.dumps(r,allow_nan=False)+"\n" for r in trajectory))
    summary={"catalog_distinct_ids":len(entries),"legacy_validated":legacy_count,"total_distinct_ids":len(entries)+legacy_count,
             "distinct_public_fingerprints":len(exacts),"distinct_logical_fingerprints":len(logicals),"source_counts":dict(counts),
             "family_counts":dict(Counter(r["family"] for r in entries)),"domain_counts":dict(Counter(r["domain"] for r in entries)),
             "entries":entries,"scope":"all validated catalog IDs, includes intentionally related variants and overlapping logical content; not one contamination-clean split"}
    (out/"manifest.json").write_text(json.dumps(summary,indent=2)+"\n")
    perf={"catalog_validated":len(timings),"total_validation_ms":round(sum(timings),2),"median_validation_ms":round(sorted(timings)[len(timings)//2],2),
          "p95_validation_ms":round(sorted(timings)[int(.95*(len(timings)-1))],2),"export_sample":len(paths),"exports":exports,"trajectory_records":len(trajectory)}
    perf["dashboard"]={"catalog_tasks_validated":len(timings),"median_validation_ms":perf["median_validation_ms"],"p95_validation_ms":perf["p95_validation_ms"],"live_provider_calls":0}
    (out/"performance.json").write_text(json.dumps(perf,indent=2)+"\n")
    (out/"reproducibility.json").write_text(json.dumps({"families_replayed":len(replay),"matched":sum(r["all_files_identical"] for r in replay),"rows":replay},indent=2)+"\n")
    print("release dataset",len(entries),legacy_count,"replays",len(replay),"exports",len(exports),flush=True)
if __name__=="__main__":main()
