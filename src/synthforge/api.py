"""Local authenticated research API; no network model calls or user-code execution."""
from __future__ import annotations
from collections import Counter,deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager,closing
import asyncio
import hashlib
import hmac
import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,HTTPException,Request,Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse,JSONResponse,Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel,ConfigDict,Field
from . import __version__
from .catalog import CATALOG_FAMILIES,generate_family
from .catalog_validation import load_catalog,validate_catalog
from .contracts import digest_model
from .local_lock import LocalLock
from .json_utils import strict_loads
from .mutation import MutationStep,Operator,mutate_bundle
from .agents import BaselineAgent,evaluate_bundle
from .benchmark import controls_spec,run_benchmark
from .experiments import ExperimentStore
from .registry import publish,registry_status,rollback
from .training import training_preflight,load_prepared
from .curriculum import curriculum_experiment
from .exports import public_rows,render_export

ID_RE=re.compile(r"sf2-[a-f0-9]{24}")
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
class Generate(Strict):
    family:str
    seed:int=Field(ge=0,le=2**32-1)
class TaskRequest(Strict):
    task_id:str=Field(pattern=r"^sf2-[a-f0-9]{24}$")
class Mutation(TaskRequest):
    operator:Operator
    seed:int=Field(ge=0,le=2**32-1)
class Selection(Strict):
    task_ids:list[str]=Field(min_length=1,max_length=30)
class Publish(Selection):
    version:str=Field(pattern=r"^[0-9]+\.[0-9]+(?:\.[0-9]+)?$",max_length=24)
class Export(Selection):
    format:Literal["json","jsonl","csv","parquet","huggingface","instruction"]
class Training(Strict):
    epochs:int=Field(default=5,ge=1,le=20)

class Jobs:
    """Single worker, persistent states and events; restart fails interrupted jobs."""
    def __init__(self,db:Path,perform):
        self.db=db;self.perform=perform;self.lock=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=1);self.closed=False
        with closing(self.connect()) as c,c:
            c.executescript("""CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, action TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL, result TEXT, error TEXT, created REAL NOT NULL, retry_of TEXT);
            CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY AUTOINCREMENT,job TEXT,action TEXT,at REAL);
            CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT);
            INSERT OR IGNORE INTO metadata VALUES('schema','1');""")
            if c.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()[0]!="1":raise ValueError("unsupported jobs schema")
            for r in c.execute("SELECT id FROM jobs WHERE status IN ('queued','running')").fetchall():
                c.execute("UPDATE jobs SET status='failed',error='interrupted by restart' WHERE id=?",(r[0],))
                c.execute("INSERT INTO audit(job,action,at) VALUES(?,'restart_failed',?)",(r[0],time.time()))
    def connect(self):
        c=sqlite3.connect(self.db,timeout=5);c.row_factory=sqlite3.Row;return c
    def _update(self,ident,status,result=None,error=None):
        with closing(self.connect()) as c,c:
            c.execute("UPDATE jobs SET status=?,result=?,error=? WHERE id=?",(status,json.dumps(result,allow_nan=False) if result is not None else None,error,ident))
            c.execute("INSERT INTO audit(job,action,at) VALUES(?,?,?)",(ident,status,time.time()))
    def _run(self,ident,action,payload):
        self._update(ident,"running")
        try:self._update(ident,"completed",self.perform(action,payload))
        except Exception as exc:
            import logging
            logging.getLogger("synthforge.jobs").warning("job %s (%s) failed: %s",ident,action,type(exc).__name__)
            messages={"generate":"generation failed or task limit reached","mutate":"mutation rejected, unsupported, or produced no change",
                      "publish":"publication failed: check duplicate content, parent lineage and unused version",
                      "rollback":"rollback target missing or invalid","evaluate":"task could not be evaluated",
                      "benchmark":"benchmark failed: check task integrity","curriculum":"prepared dataset or study configuration rejected",
                      "validate":"task could not be validated"}
            self._update(ident,"failed",error=messages.get(action,"operation failed; check inputs and worker readiness"))
    def submit(self,action,payload,retry_of=None):
        with self.lock,closing(self.connect()) as c,c:
            if self.closed:raise HTTPException(503,"workspace is shutting down")
            if c.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]>=8:raise HTTPException(429,"job queue full")
            if c.execute("SELECT count(*) FROM jobs").fetchone()[0]>=5000:raise HTTPException(409,"job history cap; start a new workspace")
            ident="job-"+uuid.uuid4().hex
            c.execute("INSERT INTO jobs VALUES(?,?,?,'queued',NULL,NULL,?,?)",(ident,action,json.dumps(payload),time.time(),retry_of))
            c.execute("INSERT INTO audit(job,action,at) VALUES(?,'queued',?)",(ident,time.time()))
            c.commit()
            self.pool.submit(self._run,ident,action,payload)
        return {"job_id":ident,"status":"queued"}
    def get(self,ident):
        with closing(self.connect()) as c:
            r=c.execute("SELECT * FROM jobs WHERE id=?",(ident,)).fetchone()
            if r is None:raise HTTPException(404,"job not found")
            d=dict(r);d["result"]=json.loads(d["result"]) if d["result"] else None;d["payload"]=json.loads(d["payload"]);return d
    def list(self,limit,offset):
        with closing(self.connect()) as c:
            return [dict(r) for r in c.execute("SELECT id, action,status,created,error,retry_of FROM jobs ORDER BY created DESC LIMIT ? OFFSET ?",(limit,offset))]
    def retry(self,ident):
        with self.lock:
            r=self.get(ident)
            if r["status"]!="failed" or r["retry_of"] is not None:raise HTTPException(409,"only original failed jobs may be retried once")
            with closing(self.connect()) as c:
                if c.execute("SELECT 1 FROM jobs WHERE retry_of=?",(ident,)).fetchone():raise HTTPException(409,"retry already exists")
            return self.submit(r["action"],r["payload"],ident)
    def close(self):
        with self.lock:self.closed=True
        self.pool.shutdown(wait=True)

def _public_result(report):
    """No full evaluator, private hashes, expected answers or candidate trace contents."""
    return {k:report[k] for k in ("task_id","family","domain","declared_difficulty","agent","status","proposal_kind","agent_ms","elapsed_ms","tool_calls") if k in report}|{
        "score": None if report["score"] is None else {k:report["score"][k] for k in ("passed","score")}}

class Workspace:
    def __init__(self,root:Path,source:Path|None,reports:Path|None,prepared:Path|None):
        root=Path(root)
        if root.is_symlink():raise ValueError("workspace must not be a symlink")
        for other in (source,reports,prepared):
            if other is not None and (root.resolve().is_relative_to(other.resolve()) or other.resolve().is_relative_to(root.resolve())):
                raise ValueError("writable workspace must be separate from researcher source and reports")
        self.root=root;root.mkdir(parents=True,exist_ok=True)
        self.guard=LocalLock(root/".workspace.lock")
        self.source=source;self.reports=reports;self.prepared=prepared
        self.index={};self.entries={};self.identities={};self.rejected=[];self.lock=threading.RLock()
        try:
            self.created=root/"tasks";self.tmp=root/"staging";self.quarantine=root/"quarantine"
            for directory in (self.created,self.tmp,self.quarantine):
                if directory.is_symlink():raise ValueError("workspace directory symlink forbidden")
                directory.mkdir(exist_ok=True)
            # Never index task metadata as accepted until the complete bundle validates.
            # Do not modify the configured read-only source: report rejected entries.
            for base in (source,self.created):
                if base is None:continue
                if not base.is_dir() or base.is_symlink():raise ValueError("invalid catalog source")
                for p in sorted(base.iterdir()):
                    if not p.is_dir() or p.is_symlink():continue
                    receipt=validate_catalog(p)
                    if not receipt.accepted:
                        self.rejected.append({"task_id":receipt.task_id,"reason":"canonical validation rejected", "location":"workspace" if base==self.created else "source"})
                        continue
                    t,private=load_catalog(p)
                    identity=(digest_model(t),digest_model(private))
                    if t.task_id in self.index:
                        if self.identities[t.task_id]!=identity:raise ValueError("conflicting task ID in source and workspace")
                        # Identical source/workspace task is harmless; retain the first.
                        continue
                    if len(self.index)>=1000:raise ValueError("workspace task cap (1000)")
                    self.index[t.task_id]=p;self.entries[t.task_id]=self.row(t);self.identities[t.task_id]=identity
            for path in (root/"jobs.sqlite",root/"experiments.sqlite"):
                if path.is_symlink() or (path.exists() and not path.is_file()):raise ValueError("invalid local database file")
            self.prepared_ready=False
            if prepared is not None:
                try:load_prepared(prepared);self.prepared_ready=True
                except (OSError,ValueError):pass
            experiments=root/"experiments.sqlite"
            if experiments.exists():ExperimentStore(experiments).recover_interrupted()
            self.jobs=Jobs(root/"jobs.sqlite",self.perform)
        except BaseException:
            self.guard.close()
            raise

    def close(self):
        try:self.jobs.close()
        finally:self.guard.close()

    @staticmethod
    def row(t):
        return {"task_id":t.task_id,"family":t.family,"domain":t.domain,"difficulty":t.difficulty.level,"instructions":t.instructions,"output":t.expected_output.kind}
    def path(self,ident):
        if not ID_RE.fullmatch(ident) or ident not in self.index:raise HTTPException(404,"task not found")
        return self.index[ident]
    def selection(self,ids):
        if len(set(ids))!=len(ids):raise HTTPException(422,"duplicate task IDs")
        return [self.path(i) for i in ids]
    def store(self,p):
        receipt=validate_catalog(p)
        if not receipt.accepted:raise ValueError("generated bundle rejected")
        t,private=load_catalog(p);identity=(digest_model(t),digest_model(private))
        with self.lock:
            old=self.index.get(t.task_id)
            if old is not None:
                if validate_catalog(old).accepted:
                    if self.identities[t.task_id]!=identity:raise ValueError("conflicting existing task ID")
                    return self.entries[t.task_id]
                self.rejected.append({"task_id":t.task_id,"reason":"existing bundle failed revalidation","location":"workspace" if old.parent==self.created else "source"})
                self.index.pop(t.task_id,None);self.entries.pop(t.task_id,None);self.identities.pop(t.task_id,None)
            if len(self.index)>=1000:raise ValueError("task cap")
            target=self.created/t.task_id
            if target.exists() or target.is_symlink():
                # Preserve bad workspace-owned copies instead of deleting or overwriting.
                if not target.is_symlink() and validate_catalog(target).accepted:
                    existing,ep=load_catalog(target)
                    if (digest_model(existing),digest_model(ep))!=identity:raise ValueError("conflicting workspace task ID")
                    self.index[t.task_id]=target;self.entries[t.task_id]=self.row(t);self.identities[t.task_id]=identity
                    return self.entries[t.task_id]
                target.rename(self.quarantine/(t.task_id+"-"+uuid.uuid4().hex))
            p.rename(target);self.index[t.task_id]=target;self.entries[t.task_id]=self.row(t);self.identities[t.task_id]=identity
            return self.entries[t.task_id]

    def perform(self,action,d):
        if action in ("generate","mutate"):
            import tempfile
            with tempfile.TemporaryDirectory(dir=self.tmp) as temp:
                p=Path(temp)/"bundle"
                if action=="generate":generate_family(d["family"],d["seed"],p)
                else:mutate_bundle(self.path(d["task_id"]),MutationStep(operator=d["operator"],seed=d["seed"]),p)
                return self.store(p)
        if action=="validate":
            receipt=validate_catalog(self.path(d["task_id"]))
            return {"task_id":d["task_id"],"accepted":receipt.accepted,"checks":[{"name":c.name,"passed":c.passed} for c in receipt.checks]}
        if action=="evaluate":return _public_result(evaluate_bundle(self.path(d["task_id"]),BaselineAgent()))
        if action=="benchmark":
            spec=controls_spec()
            r=run_benchmark(self.selection(d["task_ids"]),spec,ExperimentStore(self.root/"experiments.sqlite"))
            return {"experiment_id":r["experiment_id"],"agents":r["agents"],"paired":r["paired"],"failure_analysis":r["failure_analysis"]}
        if action=="publish":
            snap=publish(self.root/"registry",d["version"],tuple(self.selection(d["task_ids"])))
            return {"version":snap.version,"tasks":len(snap.entries)}
        if action=="rollback":return {"version":rollback(self.root/"registry",d["version"])}
        if action=="curriculum":
            if self.prepared is None:raise ValueError("no prepared data configured")
            r=curriculum_experiment(self.prepared,epochs=d["epochs"])
            return {k:r[k] for k in ("kind","counts","summary","scope")}
        raise ValueError("unknown action")

    def report(self,name):
        allowed={"curriculum","generalization","ablation","release-summary","performance","security","reproducibility"}
        if self.reports is None or name not in allowed:return None
        p=self.reports/f"{name}.json"
        if not p.is_file() or p.is_symlink() or p.stat().st_size>20_000_000:return None
        try:
            r=strict_loads(p.read_bytes())
            if not isinstance(r,dict):raise ValueError("invalid report")
        except (OSError,ValueError,RecursionError):
            raise HTTPException(409,"research report is malformed or unavailable") from None
        if name=="curriculum":
            return {k:r[k] for k in ("kind","counts","summary","scope")}|{"curves":[{"schedule":x["schedule"],"seed":x["seed"],"history":x["history"]} for x in r["runs"] if x["seed"]==r["runs"][0]["seed"]]}
        if name=="generalization":return {k:r[k] for k in ("groups","paired_constraint_shift","scope")}
        if name=="ablation":return {k:{a:b for a,b in v.items() if a!="rows"} if isinstance(v,dict) else v for k,v in r.items()}
        # Explicit allowlist of researcher-created safe aggregate files.
        return r

class BodyLimit:
    """Reject unauthorized/ambiguous writes before reading any request body."""
    def __init__(self,app,token):self.app=app;self.authorization=("Bearer "+token).encode("ascii")
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or not scope.get("path","").startswith("/api/") or scope.get("method") not in ("POST","PUT","PATCH"):
            return await self.app(scope,receive,send)
        async def reject(status,code,message):
            return await JSONResponse({"error":{"code":code,"message":message}},status,headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})(scope,receive,send)
        headers=scope.get("headers",[])
        auth=[v for k,v in headers if k.lower()==b"authorization"]
        if len(auth)!=1 or not hmac.compare_digest(auth[0],self.authorization):
            return await reject(401,"unauthorized","Bearer token required")
        lengths=[v for k,v in headers if k.lower()==b"content-length"]
        if not lengths:return await reject(411,"length_required","Content-Length required")
        if len(lengths)!=1 or len(lengths[0])>10 or not lengths[0].isdigit() or int(lengths[0])>65536 or any(k.lower()==b"transfer-encoding" for k,_ in headers):
            return await reject(413,"body_limit","invalid length or transfer encoding")
        declared=int(lengths[0]);body=bytearray();frames=0
        try:
            async with asyncio.timeout(10):
                while True:
                    message=await receive()
                    if message["type"]=="http.disconnect":return
                    chunk=message.get("body",b"");frames+=1
                    if len(body)+len(chunk)>65536 or len(body)+len(chunk)>declared or frames>8192:
                        return await reject(413,"body_limit","request body exceeds declared length or limit")
                    body.extend(chunk)
                    if not message.get("more_body",False):break
        except TimeoutError:
            return await reject(408,"body_timeout","request body deadline exceeded")
        if len(body)!=declared:return await reject(400,"body_length","request body length mismatch")
        if body:
            try:strict_loads(bytes(body))
            except (ValueError,RecursionError):return await reject(422,"invalid_json","request must contain strict JSON")
        used=False
        async def replay():
            nonlocal used
            if not used:
                used=True;return {"type":"http.request","body":bytes(body),"more_body":False}
            return await receive()
        await self.app(scope,replay,send)


def create_app(root:Path,*,token:str,source:Path|None=None,reports:Path|None=None,prepared:Path|None=None,rate_limit:int=240):
    if not isinstance(token,str) or not re.fullmatch(r"[!-~]{24,512}",token):raise ValueError("SYNTHFORGE_API_TOKEN must be 24–512 printable ASCII characters without spaces")
    if type(rate_limit) is not int or not 1<=rate_limit<=10000:raise ValueError("invalid rate limit")
    ws=Workspace(root,source,reports,prepared);hits=deque();lock=threading.Lock()
    @asynccontextmanager
    async def lifespan(app):
        try:yield
        finally:ws.close()
    app=FastAPI(title="SynthForge AI local research API",version=__version__,lifespan=lifespan)
    app.state.workspace=ws
    original_openapi=app.openapi
    def openapi():
        schema=original_openapi()
        schema.setdefault("components",{}).setdefault("securitySchemes",{})["LocalBearer"]={"type":"http","scheme":"bearer"}
        for path,methods in schema["paths"].items():
            if path.startswith("/api/"):
                for method in methods.values():
                    if isinstance(method,dict):method["security"]=[{"LocalBearer":[]}]
        return schema
    app.openapi=openapi
    @app.middleware("http")
    async def guard(request:Request,call_next):
        if request.url.path.startswith("/api/"):
            if len(request.headers.getlist("authorization"))!=1 or not hmac.compare_digest(request.headers.get("authorization","").encode(),("Bearer "+token).encode()):
                return JSONResponse({"error":{"code":"unauthorized","message":"Bearer token required"}},401)
            origin=request.headers.get("origin")
            if origin and origin!=str(request.base_url).rstrip("/"):
                return JSONResponse({"error":{"code":"origin","message":"invalid origin"}},403)
            with lock:
                now=time.monotonic()
                while hits and hits[0]<=now-60:hits.popleft()
                if len(hits)>=rate_limit:return JSONResponse({"error":{"code":"rate_limit","message":"request limit reached"}},429)
                hits.append(now)
            length=request.headers.get("content-length")
            if length is not None and (len(length)>10 or not length.isascii() or not length.isdecimal() or int(length)>65536):
                return JSONResponse({"error":{"code":"body_limit","message":"body too large"}},413)
            if request.method in ("POST","PUT","PATCH"):
                # No chunked or indefinite body on this local bounded API.
                if length is None:return JSONResponse({"error":{"code":"length_required","message":"Content-Length required"}},411)
                if request.headers.get("transfer-encoding"):return JSONResponse({"error":{"code":"body_limit","message":"transfer encoding forbidden"}},413)
        response=await call_next(request)
        response.headers["X-Content-Type-Options"]="nosniff";response.headers["Cache-Control"]="no-store"
        response.headers["X-Frame-Options"]="DENY";response.headers["Referrer-Policy"]="no-referrer"
        if request.url.path=="/":response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
        return response
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request,exc):
        return JSONResponse({"error":{"code":str(exc.status_code),"message":exc.detail}},exc.status_code)
    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc):
        return JSONResponse({"error":{"code":"invalid_request","message":"request validation failed","fields":[list(e["loc"]) for e in exc.errors()]}},422)
    @app.exception_handler(ValueError)
    async def value_error(request,exc):
        return JSONResponse({"error":{"code":"invalid_operation","message":"operation rejected; check input and task validation"}},422)
    assets=Path(__file__).parent/"web"
    @app.get("/",include_in_schema=False)
    def home():return FileResponse(assets/"index.html")
    @app.get("/assets/dashboard.css",include_in_schema=False)
    def css():return FileResponse(assets/"dashboard.css",media_type="text/css")
    @app.get("/assets/dashboard.js",include_in_schema=False)
    def js():return FileResponse(assets/"dashboard.js",media_type="application/javascript")
    @app.get("/health")
    def health():return {"status":"ok","version":__version__}
    @app.get("/api/readiness")
    def ready():return {"status":"ready","local_model":training_preflight(),"prepared_configured":ws.prepared is not None,"prepared_ready":ws.prepared_ready,"network_providers_enabled":False}
    @app.get("/api/catalog")
    def catalog():return {"families":list(CATALOG_FAMILIES)}
    @app.get("/api/overview")
    def overview():
        with ws.lock:rows=list(ws.entries.values())
        return {"tasks":len(rows),"rejected_bundles":len(ws.rejected),"families":len({r["family"] for r in rows}),"domains":dict(Counter(r["domain"] for r in rows)),
                "difficulty":dict(Counter(r["difficulty"] for r in rows)),"outputs":dict(Counter(r["output"] for r in rows))}
    @app.get("/api/quarantine")
    def quarantine(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0)):
        with ws.lock:return {"total":len(ws.rejected),"items":ws.rejected[offset:offset+limit]}
    @app.get("/api/tasks")
    def tasks(offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),domain:str|None=None,family:str|None=None):
        with ws.lock:rows=sorted(ws.entries.values(),key=lambda r:(r["family"],r["task_id"]))
        rows=[r for r in rows if (not domain or r["domain"]==domain) and (not family or r["family"]==family)]
        return {"total":len(rows),"offset":offset,"items":rows[offset:offset+limit]}
    @app.get("/api/tasks/{task_id}")
    def task(task_id:str):
        p=ws.path(task_id)
        if not validate_catalog(p).accepted:raise HTTPException(409,"task failed validation")
        t,_=load_catalog(p)
        return t.model_dump(mode="json")
    @app.get("/api/tasks/{task_id}/artifact/{name:path}")
    def artifact(task_id:str,name:str):
        p=ws.path(task_id)
        if not validate_catalog(p).accepted:raise HTTPException(409,"task failed validation")
        t,_=load_catalog(p)
        a=next((a for a in t.artifacts if a.path==name),None)
        if a is None:raise HTTPException(404,"artifact not declared public")
        raw=(p/"public"/a.path).read_bytes()
        if len(raw)!=a.size_bytes or hashlib.sha256(raw).hexdigest()!=a.sha256:raise HTTPException(409,"artifact integrity failure")
        return Response(raw,media_type="application/octet-stream",headers={"Content-Disposition":'attachment; filename="public-artifact"'})
    @app.post("/api/tasks/generate",status_code=202)
    def generate(d:Generate):
        if d.family not in CATALOG_FAMILIES:raise HTTPException(422,"unknown family")
        return ws.jobs.submit("generate",d.model_dump())
    @app.post("/api/tasks/mutate",status_code=202)
    def mutate(d:Mutation):
        ws.path(d.task_id);return ws.jobs.submit("mutate",d.model_dump())
    @app.post("/api/tasks/validate",status_code=202)
    def validate(d:TaskRequest):
        ws.path(d.task_id);return ws.jobs.submit("validate",d.model_dump())
    @app.post("/api/evaluate",status_code=202)
    def evaluate(d:TaskRequest):
        ws.path(d.task_id);return ws.jobs.submit("evaluate",d.model_dump())
    @app.post("/api/benchmarks",status_code=202)
    def benchmark(d:Selection):
        ws.selection(d.task_ids);return ws.jobs.submit("benchmark",d.model_dump())
    @app.get("/api/experiments")
    def experiments():
        p=ws.root/"experiments.sqlite";return {"items":ExperimentStore(p).list() if p.is_file() else []}
    @app.get("/api/experiments/{ident}")
    def experiment(ident:str):
        p=ws.root/"experiments.sqlite"
        if not p.is_file() or not re.fullmatch(r"exp-[a-f0-9]{32}",ident):raise HTTPException(404,"experiment not found")
        try:r=ExperimentStore(p).report(ident)
        except ValueError:raise HTTPException(404,"experiment not found or integrity failure") from None
        return {"experiment_id":ident,"status":r["status"],"outcomes":[_public_result(x) for x in r["outcomes"]],
                "events":r["events"]}
    @app.get("/api/experiments/{ident}/trajectories")
    def trajectories(ident:str):
        p=ws.root/"experiments.sqlite"
        if not p.is_file() or not re.fullmatch(r"exp-[a-f0-9]{32}",ident):raise HTTPException(404,"experiment not found")
        try:r=ExperimentStore(p).report(ident)
        except ValueError:raise HTTPException(404,"experiment not found or integrity failure") from None
        rows=[{"task_id":x["task_id"],"agent":x["agent"],"status":x["status"],
          "trace":[{k:e[k] for k in ("sequence","action","path","bytes","kind","status","candidate_sha256") if k in e} for e in x["trace"]]} for x in r["outcomes"]]
        return Response("".join(json.dumps(x,allow_nan=False)+"\n" for x in rows),media_type="application/x-ndjson",
                        headers={"Content-Disposition":'attachment; filename="trajectories.jsonl"'})
    @app.get("/api/datasets")
    def datasets():
        p=ws.root/"registry";return registry_status(p) if (p/"versions").is_dir() else {"active_version":None,"versions":[],"object_count":0}
    @app.post("/api/datasets/publish",status_code=202)
    def dataset(d:Publish):
        ws.selection(d.task_ids);return ws.jobs.submit("publish",d.model_dump())
    @app.post("/api/datasets/{version}/rollback",status_code=202)
    def restore(version:str):
        if not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?",version):raise HTTPException(422,"invalid version")
        return ws.jobs.submit("rollback",{"version":version})
    @app.post("/api/training/curriculum",status_code=202)
    def train(d:Training):
        if not ws.prepared_ready:raise HTTPException(409,"no valid prepared data configured")
        return ws.jobs.submit("curriculum",d.model_dump())
    @app.get("/api/jobs")
    def jobs(limit:int=Query(25,ge=1,le=100),offset:int=Query(0,ge=0)):
        return {"items":ws.jobs.list(limit,offset)}
    @app.get("/api/jobs/{ident}")
    def job(ident:str):return ws.jobs.get(ident)
    @app.post("/api/jobs/{ident}/retry",status_code=202)
    def retry(ident:str):return ws.jobs.retry(ident)
    @app.get("/api/reports/{name}")
    def report(name:str):
        try:r=ws.report(name)
        except (KeyError,TypeError,IndexError,AttributeError):raise HTTPException(409,"research report is malformed") from None
        if r is None:raise HTTPException(404,"report not available")
        return r
    @app.post("/api/export")
    def export(d:Export):
        rows=public_rows(ws.selection(d.task_ids));data,media,ext=render_export(rows,d.format)
        return Response(data,media_type=media,headers={"Content-Disposition":f'attachment; filename="synthforge-public.{ext}"',
                       "X-Content-SHA256":hashlib.sha256(data).hexdigest()})
    app.add_middleware(BodyLimit,token=token)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver","[::1]"])
    return app
