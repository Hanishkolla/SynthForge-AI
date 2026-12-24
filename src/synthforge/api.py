"""Local authenticated research API; no network model calls or user-code execution."""
from __future__ import annotations
from collections import Counter,deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager,closing
import hashlib
import hmac
import json
import os
import re
import shutil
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
from .mutation import MutationStep,Operator,mutate_bundle
from .agents import BaselineAgent,evaluate_bundle
from .benchmark import BenchmarkSpec,controls_spec,run_benchmark
from .experiments import ExperimentStore
from .registry import publish,registry_status,verify_snapshot,rollback
from .training import training_preflight
from .curriculum import curriculum_experiment
from .exports import public_rows,render_export,FORMATS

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
        self.db=db;self.perform=perform;self.lock=threading.RLock();self.pool=ThreadPoolExecutor(max_workers=1)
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
        except Exception:self._update(ident,"failed",error="operation failed; check inputs, validation and worker readiness")
    def submit(self,action,payload,retry_of=None):
        with self.lock,closing(self.connect()) as c,c:
            if c.execute("SELECT count(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]>=8:raise HTTPException(429,"job queue full")
            if c.execute("SELECT count(*) FROM jobs").fetchone()[0]>=5000:raise HTTPException(409,"job history cap; start a new workspace")
            ident="job-"+uuid.uuid4().hex
            c.execute("INSERT INTO jobs VALUES(?,?,?,'queued',NULL,NULL,?,?)",(ident,action,json.dumps(payload),time.time(),retry_of))
            c.execute("INSERT INTO audit(job,action,at) VALUES(?,'queued',?)",(ident,time.time()))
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
    def close(self):self.pool.shutdown(wait=True)

def _public_result(report):
    """No full evaluator, private hashes, expected answers or candidate trace contents."""
    return {k:report[k] for k in ("task_id","family","domain","declared_difficulty","agent","status","proposal_kind","agent_ms","elapsed_ms","tool_calls") if k in report}|{
        "score": None if report["score"] is None else {k:report["score"][k] for k in ("passed","score")}}

class Workspace:
    def __init__(self,root:Path,source:Path|None,reports:Path|None,prepared:Path|None):
        self.root=root;root.mkdir(parents=True,exist_ok=True);self.created=root/"tasks";self.created.mkdir(exist_ok=True)
        self.tmp=root/"staging";self.tmp.mkdir(exist_ok=True)
        self.source=source;self.reports=reports;self.prepared=prepared;self.index={};self.entries={};self.lock=threading.RLock()
        for base in (source,self.created):
            if base is None:continue
            if not base.is_dir() or base.is_symlink():raise ValueError("invalid catalog source")
            for p in sorted(base.iterdir()):
                if not p.is_dir() or p.is_symlink():continue
                t,_=load_catalog(p)
                if t.task_id in self.index:raise ValueError("duplicate source task ID")
                self.index[t.task_id]=p;self.entries[t.task_id]=self.row(t)
        self.jobs=Jobs(root/"jobs.sqlite",self.perform)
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
        t,_=load_catalog(p)
        with self.lock:
            if t.task_id not in self.index:
                if len(self.index)>=1000:raise ValueError("task cap")
                target=self.created/t.task_id;p.rename(target);self.index[t.task_id]=target;self.entries[t.task_id]=self.row(t)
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
        r=json.loads(p.read_text())
        if name=="curriculum":
            return {k:r[k] for k in ("kind","counts","summary","scope")}|{"curves":[{"schedule":x["schedule"],"seed":x["seed"],"history":x["history"]} for x in r["runs"] if x["seed"]==r["runs"][0]["seed"]]}
        if name=="generalization":return {k:r[k] for k in ("groups","paired_constraint_shift","scope")}
        if name=="ablation":return {k:{a:b for a,b in v.items() if a!="rows"} if isinstance(v,dict) else v for k,v in r.items()}
        # Explicit allowlist of researcher-created safe aggregate files.
        return r

class BodyLimit:
    def __init__(self,app):self.app=app
    async def __call__(self,scope,receive,send):
        if scope["type"]!="http" or not scope.get("path","").startswith("/api/") or scope.get("method") not in ("POST","PUT","PATCH"):
            return await self.app(scope,receive,send)
        chunks=[];size=0
        while True:
            message=await receive()
            if message["type"]=="http.disconnect":return
            chunk=message.get("body",b"");size+=len(chunk)
            if size>65536:
                return await JSONResponse({"error":{"code":"body_limit","message":"body too large"}},413)(scope,receive,send)
            chunks.append(chunk)
            if not message.get("more_body",False):break
        used=False
        async def replay():
            nonlocal used
            if not used:
                used=True;return {"type":"http.request","body":b"".join(chunks),"more_body":False}
            return await receive()
        await self.app(scope,replay,send)

def create_app(root:Path,*,token:str,source:Path|None=None,reports:Path|None=None,prepared:Path|None=None,rate_limit:int=240):
    if len(token)<24:raise ValueError("SYNTHFORGE_API_TOKEN must be at least 24 characters")
    ws=Workspace(root,source,reports,prepared);hits=deque();lock=threading.Lock()
    @asynccontextmanager
    async def lifespan(app):
        yield
        ws.jobs.close()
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
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","testserver","[::1]"])
    @app.middleware("http")
    async def guard(request:Request,call_next):
        if request.url.path.startswith("/api/"):
            if not hmac.compare_digest(request.headers.get("authorization","").encode(),("Bearer "+token).encode()):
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
            if length is not None and (not length.isdecimal() or int(length)>65536):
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
    def ready():return {"status":"ready","local_model":training_preflight(),"prepared_configured":ws.prepared is not None,"network_providers_enabled":False}
    @app.get("/api/catalog")
    def catalog():return {"families":list(CATALOG_FAMILIES)}
    @app.get("/api/overview")
    def overview():
        with ws.lock:rows=list(ws.entries.values())
        return {"tasks":len(rows),"families":len({r["family"] for r in rows}),"domains":dict(Counter(r["domain"] for r in rows)),
                "difficulty":dict(Counter(r["difficulty"] for r in rows)),"outputs":dict(Counter(r["output"] for r in rows))}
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
        if ws.prepared is None:raise HTTPException(409,"no prepared data configured")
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
        r=ws.report(name)
        if r is None:raise HTTPException(404,"report not available")
        return r
    @app.post("/api/export")
    def export(d:Export):
        rows=public_rows(ws.selection(d.task_ids));data,media,ext=render_export(rows,d.format)
        return Response(data,media_type=media,headers={"Content-Disposition":f'attachment; filename="synthforge-public.{ext}"',
                       "X-Content-SHA256":hashlib.sha256(data).hexdigest()})
    app.add_middleware(BodyLimit)
    return app
