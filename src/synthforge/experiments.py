"""Local transactional SQLite experiment tracking; immutable config and result records."""
from __future__ import annotations
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import platform
import sqlite3
import sys
import uuid
from pathlib import Path
from .contracts import canonical_json,digest_model
from .catalog_validation import load_catalog,validate_catalog
from . import __version__

def digest(obj):return hashlib.sha256(canonical_json(obj)).hexdigest()
def now():return datetime.now(timezone.utc).isoformat()

def dataset_identity(bundles: list[Path]) -> dict:
    if not 1<=len(bundles)<=1000:raise ValueError("dataset bounds")
    entries=[]
    for path in bundles:
        if not validate_catalog(path).accepted:raise ValueError("invalid experiment bundle")
        t,p=load_catalog(path)
        entries.append({"task_id":t.task_id,"family":t.family,"domain":t.domain,
                        "difficulty":t.difficulty.level,"dataset_version":p.dataset.dataset_version,
                        "public_sha256":digest_model(t),"private_sha256":digest_model(p)})
    entries.sort(key=lambda e:e["task_id"])
    if len({e["task_id"] for e in entries})!=len(entries):raise ValueError("duplicate experiment task")
    return {"entries":entries,"sha256":digest(entries)}

class ExperimentStore:
    def __init__(self,path: Path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self._connect()) as con,con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY,value TEXT NOT NULL);
            INSERT OR IGNORE INTO metadata VALUES ('schema_version','1');
            CREATE TABLE IF NOT EXISTS experiments (
              id TEXT PRIMARY KEY, created_at TEXT NOT NULL, finished_at TEXT,
              status TEXT NOT NULL CHECK(status IN ('running','completed','failed')),
              config TEXT NOT NULL, config_sha256 TEXT NOT NULL, error_code TEXT);
            CREATE TABLE IF NOT EXISTS outcomes (
              experiment_id TEXT NOT NULL REFERENCES experiments(id), agent TEXT NOT NULL,
              task_id TEXT NOT NULL, payload TEXT NOT NULL, payload_sha256 TEXT NOT NULL,
              PRIMARY KEY(experiment_id,agent,task_id));
            CREATE TABLE IF NOT EXISTS events (
              sequence INTEGER PRIMARY KEY AUTOINCREMENT,
              experiment_id TEXT NOT NULL REFERENCES experiments(id),
              observed_at TEXT NOT NULL, action TEXT NOT NULL);
            """)
            if con.execute("SELECT value FROM metadata WHERE key='schema_version'").fetchone()[0]!="1":
                raise ValueError("unsupported experiment schema")

    def _connect(self):
        con=sqlite3.connect(self.path,timeout=5)
        con.row_factory=sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    def create(self,spec: dict,dataset:dict,agents:list[str]) -> str:
        if (not agents or len(set(agents))!=len(agents) or digest(dataset["entries"])!=dataset["sha256"]
            or not dataset["entries"]):
            raise ValueError("invalid experiment identity")
        config={"spec":spec,"dataset":dataset,"agents":agents,
                "environment":{"synthforge_version":__version__,"python":sys.version,"platform":platform.platform()}}
        body=canonical_json(config).decode()
        ident="exp-"+uuid.uuid4().hex
        with closing(self._connect()) as con,con:
            con.execute("INSERT INTO experiments VALUES (?,?,NULL,'running',?,?,NULL)",(ident,now(),body,digest(config)))
            con.execute("INSERT INTO events(experiment_id,observed_at,action) VALUES (?,?,?)",(ident,now(),"created"))
        return ident

    def _experiment(self,con,ident):
        r=con.execute("SELECT * FROM experiments WHERE id=?",(ident,)).fetchone()
        if r is None:raise ValueError("unknown experiment")
        config=json.loads(r["config"])
        if digest(config)!=r["config_sha256"] or digest(config["dataset"]["entries"])!=config["dataset"]["sha256"]:
            raise ValueError("experiment configuration integrity failure")
        return r,config

    def record(self,ident:str,row:dict):
        with closing(self._connect()) as con,con:
            con.execute("BEGIN IMMEDIATE")
            r,config=self._experiment(con,ident)
            if r["status"]!="running":raise ValueError("experiment not running")
            expected={e["task_id"]:e for e in config["dataset"]["entries"]}
            if row["agent"] not in config["agents"] or row["task_id"] not in expected:
                raise ValueError("outcome outside experiment identity")
            e=expected[row["task_id"]]
            if (row["family"],row["domain"],row["declared_difficulty"])!=(e["family"],e["domain"],e["difficulty"]):
                raise ValueError("outcome task metadata mismatch")
            if row.get("score") is not None:
                score=row["score"]
                if not (type(score["passed"]) is bool and type(score["score"]) in (int,float) and 0<=score["score"]<=1):
                    raise ValueError("invalid outcome score")
            payload=canonical_json(row).decode()
            if len(payload.encode())>256_000:raise ValueError("outcome too large")
            try:
                con.execute("INSERT INTO outcomes VALUES (?,?,?,?,?)",
                            (ident,row["agent"],row["task_id"],payload,digest(row)))
            except sqlite3.IntegrityError:
                raise ValueError("outcome already recorded") from None
            con.execute("INSERT INTO events(experiment_id,observed_at,action) VALUES (?,?,?)",(ident,now(),"outcome_recorded"))

    def finish(self,ident,*,success=True):
        with closing(self._connect()) as con,con:
            con.execute("BEGIN IMMEDIATE")
            r,config=self._experiment(con,ident)
            if r["status"]!="running":raise ValueError("experiment already terminal")
            n=con.execute("SELECT count(*) FROM outcomes WHERE experiment_id=?",(ident,)).fetchone()[0]
            if success and n!=len(config["agents"])*len(config["dataset"]["entries"]):
                raise ValueError("experiment incomplete")
            status="completed" if success else "failed"
            con.execute("UPDATE experiments SET status=?,finished_at=?,error_code=? WHERE id=?",
                        (status,now(),None if success else "execution_interrupted",ident))
            con.execute("INSERT INTO events(experiment_id,observed_at,action) VALUES (?,?,?)",(ident,now(),status))

    def report(self,ident):
        with closing(self._connect()) as con:
            r,config=self._experiment(con,ident)
            outcomes=[]
            for o in con.execute("SELECT * FROM outcomes WHERE experiment_id=? ORDER BY agent,task_id",(ident,)):
                data=json.loads(o["payload"])
                if digest(data)!=o["payload_sha256"] or data["agent"]!=o["agent"] or data["task_id"]!=o["task_id"]:
                    raise ValueError("experiment outcome integrity failure")
                outcomes.append(data)
            events=[dict(x) for x in con.execute("SELECT sequence,observed_at,action FROM events WHERE experiment_id=? ORDER BY sequence",(ident,))]
            return {"experiment_id":ident,"status":r["status"],"created_at":r["created_at"],"finished_at":r["finished_at"],
                    "config":config,"config_sha256":r["config_sha256"],"outcomes":outcomes,"events":events}

    def recover_interrupted(self):
        """Called only when exclusive local workspace ownership is established."""
        with closing(self._connect()) as con,con:
            con.execute("BEGIN IMMEDIATE")
            ids=[r[0] for r in con.execute("SELECT id FROM experiments WHERE status='running'")]
            for ident in ids:
                con.execute("UPDATE experiments SET status='failed',finished_at=?,error_code='interrupted_restart' WHERE id=?",(now(),ident))
                con.execute("INSERT INTO events(experiment_id,observed_at,action) VALUES(?,?,?)",(ident,now(),"failed"))
            return len(ids)

    def list(self):
        with closing(self._connect()) as con:
            return [dict(r) for r in con.execute("SELECT id,status,created_at,finished_at FROM experiments ORDER BY created_at,id")]
