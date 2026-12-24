"""Leakage-gated SFT preparation and optional local-only PEFT LoRA training.

Actual LLM training needs explicitly supplied trusted local weights and optional
dependencies. CPU smoke uses a tiny frozen linear model, not a language model.
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
import math
import random
import re
from pathlib import Path
from collections import Counter
from .catalog_validation import load_catalog
from .contamination import registry_splits,audit_splits
from .contracts import canonical_json,PublicTaskV2
from .json_utils import strict_loads
from .mutation import resolve_record
from .materials import SqlMaterial
from .registry import read_snapshot,verify_snapshot

SYSTEM="Solve the supplied synthetic professional task. Return exactly one JSON object with string keys kind and candidate. kind is sql, python, or json. candidate is the complete solution. No Markdown."

def _sha(p:Path):return hashlib.sha256(p.read_bytes()).hexdigest()

def _public_prompt(bundle,task):
    arts={}
    for a in task.artifacts:
        if a.media_type.startswith("text/") or a.media_type=="application/json":
            path=bundle/"public"/a.path
            if path.is_symlink() or not path.is_file():raise ValueError("invalid public artifact")
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=a.sha256 or len(raw)!=a.size_bytes:
                raise ValueError("public artifact changed during training export")
            arts[a.path]=raw.decode()
    prompt=json.dumps({"task":task.model_dump(mode="json"),"public_artifacts":arts},ensure_ascii=False)
    if len(prompt.encode())>65_536:raise ValueError("training prompt byte limit")
    return prompt

def _target(task,private):
    m=resolve_record(task.family,private.generation).blueprint.evaluator
    if isinstance(m,SqlMaterial):
        return json.dumps({"kind":"sql","candidate":m.reference},ensure_ascii=False)
    if m.submission=="python":return json.dumps({"kind":"python","candidate":m.reference},ensure_ascii=False)
    return json.dumps({"kind":"json","candidate":json.dumps(m.cases[0].expected,ensure_ascii=False,allow_nan=False)},ensure_ascii=False)

def prepare_training(registry:Path,version:str,output:Path,*,allow_review_flags=False):
    # Membership before loading private material; no pilot allowed.
    snap=read_snapshot(registry,version)
    if {e.split for e in snap.entries}!={"train","validation","evaluation"}:
        raise ValueError("SFT requires train, validation and evaluation family-disjoint registry entries")
    grouped=registry_splits(registry,version)
    audit=audit_splits(grouped)
    if not audit["accepted"]:raise ValueError("contamination blockers; training export refused")
    if audit["review_flagged_pairs"] and not allow_review_flags:
        raise ValueError("review flags require explicit allow_review_flags after review")
    output=Path(output)
    if output.resolve().is_relative_to(Path(registry).resolve()):raise ValueError("export outside registry")
    output.mkdir(parents=True,exist_ok=False)
    records={}
    names={"train":"train.jsonl","validation":"validation.jsonl","evaluation":"evaluation_public.jsonl"}
    for split,paths in sorted(grouped.items()):
        rows=[]
        for p in sorted(paths):
            task,private=load_catalog(p)
            messages=[{"role":"system","content":SYSTEM},{"role":"user","content":_public_prompt(p,task)}]
            if split!="evaluation":messages.append({"role":"assistant","content":_target(task,private)})
            rows.append({"task_id":task.task_id,"family":task.family,"domain":task.domain,
                         "difficulty":task.difficulty.level,"split":split,"messages":messages})
        rows.sort(key=lambda r:r["task_id"])
        path=output/names[split]
        with path.open("x",encoding="utf-8") as f:
            for row in rows:f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+"\n")
        records[split]={"file":path.name,"count":len(rows),"sha256":_sha(path),
                        "task_ids":[r["task_id"] for r in rows],"families":sorted({r["family"] for r in rows})}
    provenance={"kind":"synthforge_sft_manifest","schema_version":"1.0","dataset_id":snap.dataset_id,"dataset_version":version,
                "registry_snapshot_sha256":hashlib.sha256(canonical_json(snap.model_dump(mode="json"))).hexdigest(),
                "records":records,"contamination_audit":audit,"review_flags_explicitly_allowed":allow_review_flags,
                "scope":"Validated synthetic SFT train/validation labels; evaluation public prompts only. Private references stay in researcher registry."}
    (output/"manifest.json").write_text(json.dumps(provenance,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return provenance

def _check_prepared_row(row, split):
    fields={"task_id","family","domain","difficulty","split","messages"}
    if not isinstance(row,dict) or set(row)!=fields or row["split"]!=split:
        raise ValueError("invalid prepared record fields or split")
    messages=row["messages"]
    roles=["system","user"] if split=="evaluation" else ["system","user","assistant"]
    if not isinstance(messages,list) or len(messages)!=len(roles):
        raise ValueError("prepared evaluation label leak or malformed messages")
    for message,role in zip(messages,roles):
        if (not isinstance(message,dict) or set(message)!={"role","content"}
            or message["role"]!=role or not isinstance(message["content"],str)):
            raise ValueError("prepared evaluation label leak or malformed messages")
    if messages[0]["content"]!=SYSTEM or len(messages[1]["content"].encode("utf-8"))>65_536:
        raise ValueError("invalid prepared system or public prompt")
    prompt=strict_loads(messages[1]["content"])
    if not isinstance(prompt,dict) or set(prompt)!={"task","public_artifacts"}:
        raise ValueError("invalid public prompt layout")
    task=PublicTaskV2.model_validate_json(json.dumps(prompt["task"],allow_nan=False))
    if (row["task_id"],row["family"],row["domain"],row["difficulty"])!=(task.task_id,task.family,task.domain,task.difficulty.level) or type(row["difficulty"]) is not int:
        raise ValueError("prepared row and embedded public task mismatch")
    artifacts=prompt["public_artifacts"]
    declared={a.path:a for a in task.artifacts if a.media_type.startswith("text/") or a.media_type=="application/json"}
    if not isinstance(artifacts,dict) or set(artifacts)!=set(declared):
        raise ValueError("prepared public artifact membership mismatch")
    for name,a in declared.items():
        value=artifacts[name]
        if not isinstance(value,str):raise ValueError("invalid public artifact text")
        raw=value.encode("utf-8")
        if len(raw)!=a.size_bytes or hashlib.sha256(raw).hexdigest()!=a.sha256:
            raise ValueError("prepared public artifact checksum mismatch")
    if split!="evaluation":
        target=strict_loads(messages[2]["content"])
        kind={"sql_rows":"sql","file_state":"python","structured_json":"json"}.get(task.expected_output.kind)
        if (not isinstance(target,dict) or set(target)!={"kind","candidate"} or target["kind"]!=kind
            or not isinstance(target["candidate"],str) or not target["candidate"].strip()
            or len(target["candidate"].encode("utf-8"))>task.resource_budget.max_input_bytes):
            raise ValueError("invalid prepared assistant target contract")
        if kind=="json":strict_loads(target["candidate"])
    return task


def load_prepared(root:Path):
    """Validate checksums AND bind every row to its embedded public task.

    Checksums are integrity markers, not signatures. For actual model fitting,
    verify_prepared_registry also compares all labels and prompts to the source.
    """
    root=Path(root);mp=root/"manifest.json"
    if root.is_symlink() or mp.is_symlink() or not mp.is_file() or mp.stat().st_size>10_000_000:
        raise ValueError("invalid prepared manifest file")
    try:
        manifest=strict_loads(mp.read_bytes())
        if not isinstance(manifest,dict):raise ValueError("invalid prepared manifest")
        audit=manifest.get("contamination_audit",{})
        names={"train":"train.jsonl","validation":"validation.jsonl","evaluation":"evaluation_public.jsonl"}
        if (manifest.get("kind")!="synthforge_sft_manifest" or manifest.get("schema_version")!="1.0"
            or not isinstance(audit,dict) or audit.get("accepted") is not True
            or audit.get("blocked_pairs")!=0 or audit.get("within_split_duplicate_tasks")!=0
            or type(audit.get("review_flagged_pairs")) is not int or audit["review_flagged_pairs"]<0
            or (audit["review_flagged_pairs"] and manifest.get("review_flags_explicitly_allowed") is not True)
            or not isinstance(manifest.get("records"),dict) or set(manifest["records"])!=set(names)
            or not isinstance(manifest.get("registry_snapshot_sha256"),str)
            or not re.fullmatch(r"[a-f0-9]{64}",manifest["registry_snapshot_sha256"])):
            raise ValueError("invalid or contaminated prepared dataset")
        rows={};ids=set();families=set();count=0
        for split,expected in names.items():
            item=manifest["records"][split];p=root/expected
            if (not isinstance(item,dict) or set(item)!={"file","count","sha256","task_ids","families"}
                or item["file"]!=expected or type(item["count"]) is not int or not 1<=item["count"]<=1000
                or not isinstance(item["task_ids"],list) or not isinstance(item["families"],list)
                or not p.is_file() or p.is_symlink() or p.stat().st_size>100_000_000):
                raise ValueError("prepared dataset checksum/layout mismatch")
            raw=p.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=item["sha256"]:
                raise ValueError("prepared dataset checksum/layout mismatch")
            lines=raw.splitlines()
            if len(lines)!=item["count"] or any(not line or len(line)>160_000 for line in lines):
                raise ValueError("prepared membership or line bound mismatch")
            count+=len(lines)
            if count>1000:raise ValueError("prepared dataset task cap")
            data=[strict_loads(line) for line in lines]
            tasks=[_check_prepared_row(r,split) for r in data]
            observed_ids={t.task_id for t in tasks};observed_families={t.family for t in tasks}
            if (len(observed_ids)!=len(data) or sorted(observed_ids)!=sorted(item["task_ids"])
                or sorted(observed_families)!=sorted(item["families"])
                or ids&observed_ids or families&observed_families):
                raise ValueError("prepared split overlap or membership mismatch")
            ids.update(observed_ids);families.update(observed_families);rows[split]=data
        if audit.get("split_counts")!={s:len(r) for s,r in rows.items()}:
            raise ValueError("prepared contamination audit membership mismatch")
        return manifest,rows
    except (KeyError,TypeError,AttributeError,RecursionError,UnicodeError) as exc:
        raise ValueError("malformed prepared dataset") from exc


def verify_prepared_registry(prepared:Path,registry:Path,version:str):
    """Bind every prompt and label to a freshly verified, split-safe registry."""
    manifest,rows=load_prepared(prepared)
    snap=read_snapshot(registry,version)
    if (manifest.get("dataset_version")!=version or manifest.get("dataset_id")!=snap.dataset_id
        or hashlib.sha256(canonical_json(snap.model_dump(mode="json"))).hexdigest()!=manifest["registry_snapshot_sha256"]):
        raise ValueError("prepared dataset source snapshot mismatch")
    grouped=registry_splits(registry,version)
    audit=audit_splits(grouped)
    if not audit["accepted"] or (audit["review_flagged_pairs"] and manifest.get("review_flags_explicitly_allowed") is not True):
        raise ValueError("prepared source registry contamination rejected")
    if set(grouped)!=set(rows):raise ValueError("prepared split membership mismatch")
    for split,paths in grouped.items():
        expected={}
        for p in paths:
            t,e=load_catalog(p)
            messages=[{"role":"system","content":SYSTEM},{"role":"user","content":_public_prompt(p,t)}]
            if split!="evaluation":messages.append({"role":"assistant","content":_target(t,e)})
            expected[t.task_id]=messages
        if {r["task_id"]:r["messages"] for r in rows[split]}!=expected:
            raise ValueError("prepared prompt or target differs from verified source registry")
    return manifest,rows

def training_preflight(model_dir:Path|None=None)->dict:
    required=("torch","transformers","peft")
    present={name:importlib.util.find_spec(name) is not None for name in required}
    local=False
    if model_dir is not None:
        p=Path(model_dir)
        local=p.is_dir() and (p/"config.json").is_file() and any(p.glob("*.safetensors"))
    return {"dependencies_present":present,"local_safe_tensor_weights_present":local,
            "ready":all(present.values()) and local,"network_downloads":False}

def _transcript(messages):
    return "SYSTEM:\n"+messages[0]["content"]+"\nUSER:\n"+messages[1]["content"]+"\nASSISTANT:\n"

def lora_train(prepared:Path,model_dir:Path,output:Path,*,rank=4,steps=50,lr=1e-4,seed=42,max_length=2048,target_modules=("q_proj","v_proj"),device="cpu",schedule="random",registry:Path|None=None,version:str|None=None):
    if not 1<=rank<=64 or not 1<=steps<=10000 or not 0<lr<=.01 or not 32<=max_length<=8192 or device not in ("cpu","cuda"):
        raise ValueError("invalid LoRA training parameters")
    if not target_modules or any(not re.fullmatch(r"[A-Za-z0-9_.]+",x) for x in target_modules):
        raise ValueError("invalid target modules")
    if schedule not in ("random","easy_to_hard","hard_to_easy"):raise ValueError("unknown schedule")
    manifest,rows=load_prepared(prepared)
    readiness=training_preflight(model_dir)
    if not readiness["ready"]:raise ValueError("LoRA unavailable: install optional dependencies and provide local safetensors model weights")
    if registry is None or version is None:raise ValueError("actual model training requires --registry and --version for source verification")
    manifest,rows=verify_prepared_registry(prepared,registry,version)
    # Import only on explicit training. No auto download or remote custom code.
    import torch
    import transformers
    import peft
    from transformers import AutoTokenizer,AutoModelForCausalLM
    from peft import LoraConfig,TaskType,get_peft_model
    if device=="cuda" and not torch.cuda.is_available():raise ValueError("CUDA unavailable")
    output=Path(output)
    if output.resolve().is_relative_to(Path(prepared).resolve()) or output.resolve().is_relative_to(Path(model_dir).resolve()):
        raise ValueError("training output must be separate")
    output.mkdir(parents=True,exist_ok=False)
    identity=local_model_identity(model_dir)
    torch.manual_seed(seed)
    if device=="cpu":torch.set_num_threads(min(4,torch.get_num_threads()))
    tokenizer=AutoTokenizer.from_pretrained(str(model_dir),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(str(model_dir),local_files_only=True,trust_remote_code=False,use_safetensors=True).to(device)
    if max_length>getattr(model.config,"max_position_embeddings",max_length):raise ValueError("max_length exceeds model context")
    model=get_peft_model(model,LoraConfig(r=rank,lora_alpha=rank*2,lora_dropout=0.0,bias="none",
                         task_type=TaskType.CAUSAL_LM,target_modules=list(target_modules)))
    trainable=[p for p in model.parameters() if p.requires_grad]
    if not trainable:raise ValueError("no trainable adapter parameters")
    def encode(row):
        prefix=tokenizer(_transcript(row["messages"]),add_special_tokens=False)["input_ids"]
        target=tokenizer(row["messages"][2]["content"],add_special_tokens=False)["input_ids"]
        if tokenizer.bos_token_id is not None:prefix=[tokenizer.bos_token_id]+prefix
        if tokenizer.eos_token_id is not None:target=target+[tokenizer.eos_token_id]
        ids=prefix+target
        if not target or len(ids)>max_length:raise ValueError("long or empty training example; increase context or reduce dataset")
        labels=[-100]*len(prefix)+target
        return {"input_ids":torch.tensor([ids],device=device),"labels":torch.tensor([labels],device=device),
                "attention_mask":torch.ones((1,len(ids)),dtype=torch.long,device=device)}
    batches={s:[encode(r) for r in rows[s]] for s in ("train","validation")}
    # Never include evaluation_public in fit or validation loss.
    def loss_on(split):
        model.eval()
        with torch.no_grad():
            losses=[float(model(**x).loss.item()) for x in batches[split]]
        return sum(losses)/len(losses)
    before={s:loss_on(s) for s in batches}
    opt=torch.optim.AdamW(trainable,lr=lr)
    order=[];history=[];epoch=0
    from .curriculum import epoch_order
    model.train()
    for update in range(steps):
        if not order:
            order=epoch_order([r["difficulty"] for r in rows["train"]],seed+epoch,schedule);epoch+=1
            order.reverse()
        batch=batches["train"][order.pop()]
        opt.zero_grad();loss=model(**batch).loss
        if not torch.isfinite(loss):raise ValueError("nonfinite training loss")
        loss.backward();torch.nn.utils.clip_grad_norm_(trainable,1.0);opt.step()
        history.append({"step":update+1,"loss":float(loss.item())})
    after={s:loss_on(s) for s in batches}
    model.save_pretrained(output/"adapter",safe_serialization=True)
    tokenizer.save_pretrained(output/"tokenizer")
    report={"kind":"local_peft_lora","status":"completed","dataset_version":manifest["dataset_version"],
            "prepared_manifest_sha256":_sha(Path(prepared)/"manifest.json"),"model_identity":identity,
            "versions":{"torch":torch.__version__,"transformers":transformers.__version__,"peft":peft.__version__},
            "rank":rank,"steps":steps,"seed":seed,"lr":lr,"device":device,"schedule":schedule,"max_length":max_length,"target_modules":list(target_modules),
            "trainable_parameters":sum(p.numel() for p in trainable),"total_parameters":sum(p.numel() for p in model.parameters()),
            "teacher_forced_loss_before":before,"teacher_forced_loss_after":after,"training_history":history,
            "held_out_task_performance":None,"scope":"teacher-forced train/validation loss; not executable task success or generalization"}
    (output/"training-report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    return report

def low_rank_smoke(seed=42,steps=120,rank=2):
    """Real CPU factor-only gradient descent on a known-rank synthetic linear problem."""
    if not 1<=rank<=3 or not 1<=steps<=1000:raise ValueError("smoke parameter bounds")
    rng=random.Random(seed);din=6;dout=3
    base=[[rng.uniform(-.5,.5) for _ in range(dout)] for _ in range(din)]
    base_digest=hashlib.sha256(canonical_json(base)).hexdigest()
    teacher_a=[[rng.uniform(-.9,.9) for _ in range(rank)] for _ in range(din)]
    teacher_b=[[rng.uniform(-.9,.9) for _ in range(dout)] for _ in range(rank)]
    A=[[rng.uniform(-.15,.15) for _ in range(rank)] for _ in range(din)]
    B=[[0.0]*dout for _ in range(rank)]
    def predict(x,a,b):
        projected=[sum(x[i]*a[i][k] for i in range(din)) for k in range(rank)]
        y=[sum(x[i]*base[i][j] for i in range(din))+sum(projected[k]*b[k][j] for k in range(rank)) for j in range(dout)]
        return y,projected
    xs=[[rng.uniform(-1,1) for _ in range(din)] for _ in range(80)]
    pairs=[(x,predict(x,teacher_a,teacher_b)[0]) for x in xs]
    train=pairs[:64];validation=pairs[64:]
    def loss(data):
        return sum(sum((u-v)**2 for u,v in zip(predict(x,A,B)[0],y)) for x,y in data)/(len(data)*dout)
    before={"train_mse":loss(train),"validation_mse":loss(validation)}
    history=[]
    for step in range(steps):
        da=[[0.0]*rank for _ in range(din)];db=[[0.0]*dout for _ in range(rank)]
        for x,y in train:
            pred,z=predict(x,A,B);grad=[2*(a-b)/(len(train)*dout) for a,b in zip(pred,y)]
            for k in range(rank):
                for j in range(dout):db[k][j]+=z[k]*grad[j]
                for i in range(din):da[i][k]+=x[i]*sum(B[k][j]*grad[j] for j in range(dout))
        for i in range(din):
            for k in range(rank):A[i][k]-=.2*da[i][k]
        for k in range(rank):
            for j in range(dout):B[k][j]-=.2*db[k][j]
        history.append({"step":step+1,"train_mse":loss(train),"validation_mse":loss(validation)})
    after={"train_mse":loss(train),"validation_mse":loss(validation)}
    return {"kind":"low_rank_linear_cpu_smoke","seed":seed,"rank":rank,"steps":steps,"train_examples":64,"validation_examples":16,
            "before":before,"after":after,"frozen_base_unchanged":base_digest==hashlib.sha256(canonical_json(base)).hexdigest(),
            "frozen_base_sha256":base_digest,"adapter":{"A":A,"B":B},"history":history,
            "scope":"actual factor-only optimization on synthetic linear regression; not language model or task-family generalization"}

def local_model_identity(model_dir:Path):
    """Hash local safe-tensor shards/config; no pickle checkpoint or network."""
    model_dir=Path(model_dir)
    weights=set(model_dir.glob("*.safetensors"))
    if not weights:raise ValueError("local safe-tensor model missing")
    tokenizer_files={model_dir/name for name in ("tokenizer.json","tokenizer_config.json","special_tokens_map.json",
        "vocab.json","merges.txt","tokenizer.model","sentencepiece.bpe.model") if (model_dir/name).is_file()}
    paths=sorted(weights|{model_dir/"config.json"}|tokenizer_files)
    records=[]
    for p in paths:
        if not p.is_file():raise ValueError("model artifact missing")
        h=hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
        records.append({"file":p.name,"bytes":p.stat().st_size,"sha256":h.hexdigest()})
    return {"files":records,"sha256":hashlib.sha256(canonical_json(records)).hexdigest()}

def evaluate_local_lora(prepared:Path,registry:Path,version:str,model_dir:Path,training_output:Path,output:Path,*,max_new_tokens=512,max_length=2048,device="cpu"):
    """Optional held-out executable comparison after training; never updates weights."""
    from .agents import Proposal,evaluate_bundle
    from .benchmark import paired_compare
    if not 1<=max_new_tokens<=2048 or not 32<=max_length<=8192 or device not in ("cpu","cuda"):
        raise ValueError("invalid local evaluation budgets")
    output=Path(output)
    if output.exists() or output.is_symlink() or any(output.resolve().is_relative_to(Path(p).resolve()) for p in (registry,training_output,model_dir,prepared)):
        raise ValueError("evaluation needs fresh report outside data/model directories")
    manifest,records=verify_prepared_registry(prepared,registry,version)
    if not training_preflight(model_dir)["ready"]:raise ValueError("local LLM evaluation dependencies/weights unavailable")
    report=json.loads((training_output/"training-report.json").read_text(encoding="utf-8"))
    identity=local_model_identity(model_dir)
    if (report.get("status")!="completed" or report.get("prepared_manifest_sha256")!=_sha(prepared/"manifest.json")
        or report.get("model_identity")!=identity):
        raise ValueError("adapter report not bound to prepared dataset/base weights")
    snapshot=read_snapshot(registry,version)
    if hashlib.sha256(canonical_json(snapshot.model_dump(mode="json"))).hexdigest()!=manifest["registry_snapshot_sha256"]:
        raise ValueError("held-out snapshot mismatch")
    splits=registry_splits(registry,version)
    bundles=splits["evaluation"]
    if {load_catalog(p)[0].task_id for p in bundles}!={r["task_id"] for r in records["evaluation"]}:
        raise ValueError("held-out membership mismatch")
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    from peft import PeftModel
    if device=="cuda" and not torch.cuda.is_available():raise ValueError("CUDA unavailable")
    tokenizer=AutoTokenizer.from_pretrained(str(training_output/"tokenizer"),local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(str(model_dir),local_files_only=True,trust_remote_code=False,use_safetensors=True).to(device)
    if max_length>getattr(model.config,"max_position_embeddings",max_length):raise ValueError("evaluation context exceeds model")
    class LocalAgent:
        def __init__(self,model,label):self.model=model;self.label=label
        def propose(self,workspace):
            data={a.path:workspace.read_text(a.path) for a in workspace.task.artifacts
                  if a.media_type.startswith("text/") or a.media_type=="application/json"}
            messages=[{"role":"system","content":SYSTEM},
                      {"role":"user","content":json.dumps({"task":workspace.task.model_dump(mode="json"),"public_artifacts":data},ensure_ascii=False)}]
            prefix=tokenizer(_transcript(messages),add_special_tokens=False)["input_ids"]
            if tokenizer.bos_token_id is not None:prefix=[tokenizer.bos_token_id]+prefix
            if len(prefix)+max_new_tokens>max_length:return Proposal("abstain",reason="context budget")
            ids=torch.tensor([prefix],device=device)
            self.model.eval()
            with torch.no_grad():
                generated=self.model.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=max_new_tokens,
                    do_sample=False,pad_token_id=tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id)
            tokens=generated[0,len(prefix):]
            usage={"input_tokens":len(prefix),"output_tokens":len(tokens)}
            try:
                def unique(pairs):
                    d={}
                    for k,v in pairs:
                        if k in d:raise ValueError("duplicate key")
                        d[k]=v
                    return d
                result=json.loads(tokenizer.decode(tokens,skip_special_tokens=True),object_pairs_hook=unique)
                if set(result)!={"kind","candidate"} or result["kind"] not in ("sql","python","json") or not isinstance(result["candidate"],str):
                    raise ValueError("invalid proposal")
                return Proposal(result["kind"],result["candidate"],usage=usage)
            except (ValueError,TypeError,RecursionError):
                return Proposal("abstain",reason="invalid structured response",usage=usage)
    # Fixed held-out task order, fresh public views; model Python goes to Docker only.
    baseline=[evaluate_bundle(p,LocalAgent(model,"local_hf_base")) for p in sorted(bundles)]
    adapter=PeftModel.from_pretrained(model,str(training_output/"adapter"),is_trainable=False,local_files_only=True)
    adapted=[evaluate_bundle(p,LocalAgent(adapter,"local_hf_lora")) for p in sorted(bundles)]
    result={"kind":"held_out_local_model_comparison","dataset_version":version,"model_identity":identity,"held_out_tasks":len(bundles),
            "comparison":paired_compare(baseline,adapted),"base":baseline,"adapted":adapted,
            "scope":"optional executable held-out comparison after training; model-generated Python needs Docker"}
    if output.resolve().is_relative_to(registry.resolve()) or output.resolve().is_relative_to(training_output.resolve()):
        raise ValueError("evaluation report should be outside registry/training output")
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2,allow_nan=False)
    return result
