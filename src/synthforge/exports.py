"""Bound public-only exports. Private SFT labels are generated via prepare-training."""
from __future__ import annotations
import csv
import hashlib
import io
import json
from pathlib import Path
from .catalog_validation import load_catalog,validate_catalog
from .training import _public_prompt
from .contracts import digest_model

FORMATS=("json","jsonl","csv","parquet","huggingface","instruction")
def public_rows(bundles:list[Path]):
    if not 1<=len(bundles)<=1000:raise ValueError("export 1–1000 tasks")
    rows=[];ids=set()
    for p in bundles:
        if not validate_catalog(p).accepted:raise ValueError("unaccepted export task")
        t,_=load_catalog(p)
        if t.task_id in ids:raise ValueError("duplicate export task")
        ids.add(t.task_id)
        rows.append({"task_id":t.task_id,"family":t.family,"domain":t.domain,"difficulty":t.difficulty.level,
                     "instructions":t.instructions,"public_sha256":digest_model(t),"public_prompt":_public_prompt(p,t)})
    return sorted(rows,key=lambda r:r["task_id"])

def _csv_value(v):
    return "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v

def render_export(rows,fmt):
    if fmt not in FORMATS:raise ValueError("unsupported format")
    if not rows:raise ValueError("no records")
    if fmt=="json":return json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False).encode(),"application/json","json"
    if fmt in ("jsonl","huggingface","instruction"):
        if fmt=="instruction":rows=[{"task_id":r["task_id"],"messages":[{"role":"user","content":r["public_prompt"]}]} for r in rows]
        return ("\n".join(json.dumps(r,ensure_ascii=False,allow_nan=False) for r in rows)+"\n").encode(),"application/x-ndjson","jsonl"
    if fmt=="csv":
        f=io.StringIO(newline="");writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader();writer.writerows({k:_csv_value(v) for k,v in r.items()} for r in rows)
        return f.getvalue().encode(),"text/csv","csv"
    try:import pyarrow as pa;import pyarrow.parquet as pq
    except ImportError:raise ValueError("Parquet requires optional pyarrow") from None
    sink=pa.BufferOutputStream();pq.write_table(pa.Table.from_pylist(rows),sink,compression="zstd")
    return sink.getvalue().to_pybytes(),"application/vnd.apache.parquet","parquet"

def export_dataset(bundles,output:Path,fmt):
    rows=public_rows(bundles);data,media,ext=render_export(rows,fmt)
    output.mkdir(parents=True,exist_ok=False);p=output/f"tasks.{ext}";p.write_bytes(data)
    manifest={"format":fmt,"records":len(rows),"file":p.name,"sha256":hashlib.sha256(data).hexdigest(),
              "task_ids":[r["task_id"] for r in rows],"license":"MIT (project synthetic material)","scope":"Public task inputs only; no solution targets or split claim. Use prepare-training for split-gated labeled SFT; verify version with researcher registry."}
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    return manifest

def trajectory_export(report):
    """Export ordered observed event metadata without candidate contents or private cases."""
    rows=[]
    for group,agents in report["outcomes"].items():
        for agent,records in agents.items():
            for r in records:
                rows.append({"group":group,"task_id":r["task_id"],"agent":agent,"status":r["status"],
                    "trace":[{k:e[k] for k in ("sequence","action","path","bytes","kind","status","candidate_sha256") if k in e} for e in r["trace"]],
                    "passed":bool(r["score"] and r["score"]["passed"])})
    return rows
