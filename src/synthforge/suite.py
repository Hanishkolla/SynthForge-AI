"""Batch research dataset generation, validation, admission and quarantine."""
from __future__ import annotations
import json
import re
import time
from itertools import combinations
from collections import Counter
from pathlib import Path
from .catalog import CATALOG_FAMILIES, DATASET_ID, DATASET_VERSION, generate_family
from .catalog_validation import content_fingerprint, validate_catalog_detailed
from .contracts import DatasetEntry, DatasetManifest

def instruction_overlap(items: list[tuple[str,str]]) -> dict:
    """Lexical repetition diagnostic, not semantic similarity or contamination proof."""
    normalized=[(family," ".join(re.findall(r"[a-z0-9]+",text.lower()))) for family,text in items]
    unique=len({text for _,text in normalized})
    identical=0;near_cross=0
    tokens=[(family,set(text.split()),text) for family,text in normalized]
    for (fa,a,ta),(fb,b,tb) in combinations(tokens,2):
        if ta==tb:identical+=1
        if fa!=fb and a|b and len(a&b)/len(a|b)>=0.85:near_cross+=1
    return {"unique_normalized_instruction_templates":unique,
            "identical_instruction_pairs":identical,
            "cross_family_token_jaccard_ge_0_85_pairs":near_cross,
            "scope":"lexical diagnostic only; repeated same-family templates are intentional"}

def run_suite(output: Path, families: tuple[str,...]=CATALOG_FAMILIES, seeds: tuple[int,...]=tuple(range(8))) -> dict:
    if not families or len(set(families))!=len(families) or any(f not in CATALOG_FAMILIES for f in families):
        raise ValueError("families must be unique registered catalog families")
    if not seeds or len(set(seeds))!=len(seeds) or any(type(s) is not int or not 0<=s<2**32 for s in seeds):
        raise ValueError("seeds must be distinct uint32 values")
    if len(families)*len(seeds)>1000:raise ValueError("suite limited to 1000 tasks")
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    for folder in ("accepted","quarantine","validation-receipts","staging"):(output/folder).mkdir()
    release_version="0.26.0" if any(f.startswith(("document.","ai.")) for f in families) else "0.19.0" if any(f.startswith("devops.") for f in families) else DATASET_VERSION
    start=time.perf_counter();entries=[];runs=[];ids=set();fingerprints=set()
    domains=Counter();family_counts=Counter();difficulties=Counter();totals=Counter();instructions=[]
    for family in families:
        for seed in seeds:
            totals["generated"]+=1
            slot=f"{family}-{seed:010}"
            staged=output/"staging"/slot
            task=generate_family(family,seed,staged)
            result=validate_catalog_detailed(staged);receipt=result.receipt
            fingerprint=content_fingerprint(task)
            accepted=receipt.accepted and task.task_id not in ids and fingerprint not in fingerprints
            duplicates=receipt.accepted and not accepted
            totals["validated"]+=int(receipt.accepted)
            totals["references_correct"]+=int(result.reference is not None and result.reference.passed)
            totals["negative_controls"]+=len(result.controls)
            totals["negative_controls_rejected"]+=sum(not c.passed for c in result.controls.values())
            totals["duplicates"]+=int(duplicates)
            if accepted:
                ids.add(task.task_id);fingerprints.add(fingerprint)
                entries.append(DatasetEntry(task_id=task.task_id,family_group=family,split="pilot"))
                domains[task.domain]+=1;family_counts[family]+=1;difficulties[str(task.difficulty.level)]+=1
                instructions.append((family,task.instructions))
                totals["accepted"]+=1;dest=output/"accepted"/slot
            else:
                totals["quarantined"]+=1;dest=output/"quarantine"/slot
            staged.rename(dest)
            (output/"validation-receipts"/f"{slot}.json").write_text(receipt.model_dump_json(indent=2)+"\n",encoding="utf-8")
            runs.append({"task_id":task.task_id,"family":family,"seed":seed,"domain":task.domain,
                "path":dest.relative_to(output).as_posix(),"accepted":accepted,
                "validation_accepted":receipt.accepted,"duplicate":duplicates,"fingerprint":fingerprint,
                "reference":result.reference.as_dict() if result.reference else None,
                "controls":{name:c.as_dict() for name,c in result.controls.items()},
                "rejections":[c.name for c in receipt.checks if not c.passed]+(["exact_duplicate"] if duplicates else [])})
    (output/"staging").rmdir()
    all_expected=totals["accepted"]==len(families)*len(seeds) and totals["negative_controls"]==totals["negative_controls_rejected"]
    report={"experiment":"milestones_3_7_catalog_correctness","dataset_version":release_version,
        "families":list(families),"seeds":list(seeds),"counts":{k:totals[k] for k in
        ("generated","validated","accepted","quarantined","references_correct","negative_controls","negative_controls_rejected","duplicates")},
        "domain_counts":dict(domains),"family_counts":dict(family_counts),"difficulty_counts_heuristic":dict(difficulties),
        "unique_content_signatures":len(fingerprints),"instruction_overlap":instruction_overlap(instructions),"all_expected":all_expected,
        "elapsed_seconds":round(time.perf_counter()-start,6),
        "scope":"offline seeded correctness and exact admission; no model, expert realism, or semantic contamination inference",
        "runs":runs}
    if entries:
        manifest=DatasetManifest(schema_version="0.2",kind="dataset_manifest",dataset_id=DATASET_ID,dataset_version=release_version,entries=tuple(entries))
        (output/"dataset-manifest.json").write_text(manifest.model_dump_json(indent=2)+"\n",encoding="utf-8")
    (output/"report.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
    return report
