"""Local immutable-version registry with content-addressed validated bundles."""
from __future__ import annotations
import hashlib
import copy
import json
import shutil
import tempfile
from pathlib import Path
from typing import Literal
from pydantic import Field, model_validator
from .catalog_validation import load_catalog, validate_catalog, content_fingerprint
from .contracts import (DatasetEntry,DatasetManifest,Domain,Digest,Identifier,Split,TaskId,Version,
                        ValidationReceipt,canonical_json,digest_model)
from .materials import SqlMaterial
from .mutation import resolve_record
from .schema import Contract
from .suite import instruction_overlap
from .v2_bundle import model_json,read_json

class RegistryEntry(Contract):
    task_id:TaskId
    domain:Domain
    family:Identifier
    split:Split
    object_id:Digest
    public_sha256:Digest
    private_sha256:Digest
    exact_fingerprint:Digest
    logical_fingerprint:Digest
    parents:tuple[TaskId,...]

class Snapshot(Contract):
    kind:Literal["registry_snapshot"]
    dataset_id:Identifier
    version:Version
    parent_version:Version|None
    entries:tuple[RegistryEntry,...]=Field(min_length=1)
    manifest_sha256:Digest
    @model_validator(mode="after")
    def invariants(self):
        if self.parent_version==self.version:raise ValueError("self parent version")
        for attr in ("task_id","object_id","exact_fingerprint","logical_fingerprint"):
            values=[getattr(e,attr) for e in self.entries]
            if len(set(values))!=len(values):raise ValueError(f"duplicate {attr} in snapshot")
        return self

def _hash(value)->str:return hashlib.sha256(canonical_json(value)).hexdigest()

def _object_id(public_sha:str,private_sha:str)->str:
    return _hash({"public_sha256":public_sha,"private_sha256":private_sha})

def logical_fingerprint(task,private)->str:
    """Order-insensitive SQL input signature; other families use public content signature.
    This is structural dedup, not semantic or embedding-based contamination detection.
    """
    b=resolve_record(task.family,private.generation).blueprint
    m=b.evaluator
    if isinstance(m,SqlMaterial):
        tables=[{"name":t.name,"columns":t.columns,
                 "rows":sorted(t.rows,key=canonical_json)} for t in sorted(m.tables,key=lambda x:x.name)]
        return _hash({"family":task.family,"instructions":task.instructions,
                     "output":task.expected_output.model_dump(mode="json"),"tables":tables})
    # Explicit order-invariant JSON-report families only. Legacy fingerprints
    # remain unchanged so historical registry objects continue to verify.
    key={"document.invoice_extract":"documents","document.table_normalization":"documents",
         "document.purchase_reconciliation":"documents","document.classification":"documents",
         "document.policy_version":"documents","ai.retrieval_ranking":"passages","ai.context_budget":"chunks",
         "ai.tool_routing":"requests","ai.citation_audit":"claims"}.get(task.family)
    if key is not None:
        data=copy.deepcopy(m.cases[0].input)
        if task.family=="document.invoice_extract":
            for d in data[key]:
                if d["text"].startswith("INVOICE"):d["text"]=d["text"].replace(";","\n")
        data[key]=sorted(data[key],key=canonical_json)
        return _hash({"family":task.family,"instructions":task.instructions,
                      "output":task.expected_output.model_dump(mode="json"),"input":data})
    return content_fingerprint(task)

def _version(value:str)->str:
    # Strict portable numeric version, no paths.
    import re
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}",value) or len(value)>40:
        raise ValueError("invalid snapshot version")
    return value

def _manifest(snapshot:Snapshot)->DatasetManifest:
    return DatasetManifest(schema_version="0.2",kind="dataset_manifest",
        dataset_id=snapshot.dataset_id,dataset_version=snapshot.version,
        entries=tuple(DatasetEntry(task_id=e.task_id,family_group=e.family,split=e.split) for e in snapshot.entries))

def _init(root:Path)->None:
    if root.is_symlink():raise ValueError("registry root symlink")
    root.mkdir(parents=True,exist_ok=True)
    for name in ("objects","versions"):
        p=root/name
        if p.is_symlink():raise ValueError("registry directory symlink")
        p.mkdir(exist_ok=True)

def _snapshot_path(root:Path,version:str)->Path:return root/"versions"/_version(version)

def read_snapshot(root:Path,version:str)->Snapshot:
    path=_snapshot_path(root,version)
    if path.is_symlink() or not path.is_dir():raise ValueError("snapshot not found")
    snap=model_json(path/"snapshot.json",Snapshot)
    manifest=model_json(path/"manifest.json",DatasetManifest)
    checksum = read_json(path/"checksum.json")
    if checksum != {"snapshot_sha256":digest_model(snap)}:
        raise ValueError("snapshot checksum mismatch")
    if snap.version!=version or manifest!=_manifest(snap) or digest_model(manifest)!=snap.manifest_sha256:
        raise ValueError("snapshot or manifest integrity failure")
    return snap

def active_version(root:Path)->str|None:
    head=root/"HEAD.json"
    if not head.exists() and not head.is_symlink():return None
    obj=read_json(head)
    if set(obj)!={"version","snapshot_sha256"}:raise ValueError("bad HEAD")
    snap=read_snapshot(root,obj["version"])
    if digest_model(snap)!=obj["snapshot_sha256"]:raise ValueError("HEAD digest mismatch")
    return snap.version

def _set_head(root:Path,snapshot:Snapshot)->None:
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=root,prefix=".head-",delete=False) as f:
        path=Path(f.name);json.dump({"version":snapshot.version,"snapshot_sha256":digest_model(snapshot)},f,indent=2);f.write("\n")
    try:path.replace(root/"HEAD.json")
    finally:path.unlink(missing_ok=True)

def _history(root:Path)->list[Snapshot]:
    result=[]
    for p in sorted((root/"versions").iterdir()):
        if p.name.startswith("."):continue
        result.append(read_snapshot(root,p.name))
    return result

def _verify_object(root:Path,entry:RegistryEntry)->None:
    if _object_id(entry.public_sha256,entry.private_sha256)!=entry.object_id:raise ValueError("object key mismatch")
    obj=root/"objects"/entry.object_id
    if obj.is_symlink() or not obj.is_dir():raise ValueError("object missing")
    bundle=obj/"bundle";task,private=load_catalog(bundle)
    receipt=model_json(obj/"receipt.json",ValidationReceipt)
    if (not receipt.accepted or receipt.task_id!=entry.task_id
        or receipt.public_sha256!=entry.public_sha256 or receipt.private_sha256!=entry.private_sha256
        or task.task_id!=entry.task_id or task.family!=entry.family or task.domain!=entry.domain
        or private.lineage.parent_task_ids!=entry.parents or digest_model(task)!=entry.public_sha256
        or digest_model(private)!=entry.private_sha256 or content_fingerprint(task)!=entry.exact_fingerprint
        or logical_fingerprint(task,private)!=entry.logical_fingerprint):
        raise ValueError("stored object metadata mismatch")
    if not validate_catalog(bundle).accepted:raise ValueError("stored object failed executable validation")

def publish(root:Path,version:str,bundles:tuple[Path,...],*,split_map:dict[str,str]|None=None)->Snapshot:
    """Publish an immutable snapshot of selected validated catalog bundles.
    Single-writer local registry. No overwrite or silent deduplication.
    """
    version=_version(version)
    if not 1<=len(bundles)<=1000:raise ValueError("snapshot needs 1–1000 bundles")
    root=Path(root);_init(root)
    if _snapshot_path(root,version).exists():raise FileExistsError("snapshot version exists")
    previous=active_version(root);history=_history(root)
    known_ids={e.task_id for s in history for e in s.entries}
    previous_splits={e.family:e.split for s in history for e in s.entries}
    entries=[];sources=[];ids=set();exact=set();logical=set();seen_families=set()
    for path in bundles:
        task,private=load_catalog(path)
        receipt=validate_catalog(path)
        if not receipt.accepted:raise ValueError(f"bundle rejected: {task.task_id}")
        public_hash=digest_model(task);private_hash=digest_model(private)
        fp=content_fingerprint(task);lp=logical_fingerprint(task,private)
        if task.task_id in ids or fp in exact or lp in logical:
            raise ValueError("duplicate task, exact content or logical SQL input in snapshot")
        ids.add(task.task_id);exact.add(fp);logical.add(lp);seen_families.add(task.family)
        split=(split_map or {}).get(task.family,"pilot")
        if task.family in previous_splits and previous_splits[task.family]!=split:
            raise ValueError("family split cannot change across registered snapshots")
        entry=RegistryEntry(task_id=task.task_id,domain=task.domain,family=task.family,split=split,
            object_id=_object_id(public_hash,private_hash),public_sha256=public_hash,private_sha256=private_hash,
            exact_fingerprint=fp,logical_fingerprint=lp,parents=private.lineage.parent_task_ids)
        entries.append(entry);sources.append((path,entry,receipt))
    if split_map and set(split_map)-seen_families:raise ValueError("split map references absent family")
    if any(parent not in known_ids|ids for entry in entries for parent in entry.parents):
        raise ValueError("parent must exist in this or a previously published snapshot")
    # Split continuity extends through composition and mutation lineage, not
    # just the display family. All parents are known by the preceding check.
    parent_splits={e.task_id:e.split for s in history for e in s.entries}
    parent_splits.update({e.task_id:e.split for e in entries})
    if any(parent_splits[p]!=e.split for e in entries for p in e.parents):
        raise ValueError("lineage parent crosses dataset split")
    entries.sort(key=lambda e:e.task_id)
    manifest=DatasetManifest(schema_version="0.2",kind="dataset_manifest",dataset_id="synthforge.local.registry",
        dataset_version=version,entries=tuple(DatasetEntry(task_id=e.task_id,family_group=e.family,split=e.split) for e in entries))
    snap=Snapshot(kind="registry_snapshot",dataset_id=manifest.dataset_id,version=version,parent_version=previous,
        entries=tuple(entries),manifest_sha256=digest_model(manifest))
    # Objects are addressed by bound contract digests. A failed publication can leave
    # an unreferenced object; no version becomes visible until complete.
    for source,entry,receipt in sources:
        dest=root/"objects"/entry.object_id
        if dest.exists():
            _verify_object(root,entry);continue
        with tempfile.TemporaryDirectory(prefix=".object-",dir=root/"objects") as tmp:
            staged=Path(tmp)/"object";staged.mkdir()
            shutil.copytree(source,staged/"bundle",symlinks=True)
            copied_task,copied_private=load_catalog(staged/"bundle")
            if digest_model(copied_task)!=entry.public_sha256 or digest_model(copied_private)!=entry.private_sha256 or not validate_catalog(staged/"bundle").accepted:
                raise ValueError("copied object changed or invalid")
            (staged/"receipt.json").write_text(receipt.model_dump_json(indent=2)+"\n",encoding="utf-8")
            staged.rename(dest)
    with tempfile.TemporaryDirectory(prefix=".version-",dir=root/"versions") as tmp:
        stage=Path(tmp)/"snapshot";stage.mkdir()
        (stage/"snapshot.json").write_text(snap.model_dump_json(indent=2)+"\n",encoding="utf-8")
        (stage/"manifest.json").write_text(manifest.model_dump_json(indent=2)+"\n",encoding="utf-8")
        (stage/"checksum.json").write_text(json.dumps({"snapshot_sha256":digest_model(snap)},indent=2)+"\n",encoding="utf-8")
        stage.rename(_snapshot_path(root,version))
    _set_head(root,snap)
    return snap

def verify_snapshot(root:Path,version:str)->dict:
    snapshot=read_snapshot(root,version)
    for entry in snapshot.entries:_verify_object(root,entry)
    return {"version":version,"accepted":True,"objects_verified":len(snapshot.entries),"snapshot_sha256":digest_model(snapshot)}

def rollback(root:Path,version:str)->str:
    verify_snapshot(root,version)
    snap=read_snapshot(root,version)
    _set_head(root,snap)
    return version

def compare_versions(root:Path,before:str,after:str)->dict:
    a=read_snapshot(root,before);b=read_snapshot(root,after)
    x={e.task_id:e for e in a.entries};y={e.task_id:e for e in b.entries}
    common=set(x)&set(y)
    return {"before":before,"after":after,"added":sorted(set(y)-set(x)),"removed":sorted(set(x)-set(y)),
            "unchanged":sorted(k for k in common if x[k]==y[k]),"changed":sorted(k for k in common if x[k]!=y[k]),
            "objects_reused":len({e.object_id for e in a.entries}&{e.object_id for e in b.entries})}

def registry_status(root:Path)->dict:
    return {"active_version":active_version(root),"versions":[s.version for s in _history(root)],
            "object_count":len([p for p in (root/"objects").iterdir() if p.is_dir() and not p.name.startswith(".")])}
