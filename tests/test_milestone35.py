"""Release research, API and security regression tests."""
from __future__ import annotations
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from synthforge.catalog import generate_family
from synthforge.catalog_validation import load_catalog,validate_catalog
from synthforge.registry import publish
from synthforge.training import prepare_training
from synthforge.curriculum import epoch_order,curriculum_experiment
from synthforge.generalization import generalization_experiment
from synthforge.ablation import ablation_experiment
from synthforge.exports import public_rows,render_export,export_dataset,trajectory_export

try:
    from fastapi.testclient import TestClient
    from synthforge.api import create_app,Jobs
    WEB=True
except ImportError:WEB=False

class ResearchReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.root=Path(cls.temp.name)
        specs=[("analytics.duplicate_events","train"),("software.pagination","train"),("document.invoice_extract","train"),
               ("data.reconciliation_report","validation"),("ai.tool_routing","evaluation"),("software.discount_rounding","evaluation")]
        cls.paths=[];split={}
        for i,(family,role) in enumerate(specs):
            path=cls.root/f"t{i}";generate_family(family,10+i,path);cls.paths.append(path);split[family]=role
        cls.registry=cls.root/"registry"
        publish(cls.registry,"1.0",tuple(cls.paths),split_map=split)
        cls.prepared=cls.root/"prepared";prepare_training(cls.registry,"1.0",cls.prepared,allow_review_flags=True)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def test_epoch_orders_permutation(self):
        for seed in range(30):
            for mode in ("random","easy_to_hard","hard_to_easy"):
                self.assertEqual(sorted(epoch_order([2,1,4,1,5,3],seed,mode)),list(range(6)))
    def test_curriculum_order(self):
        d=[5,2,4,1,3];self.assertEqual([d[i] for i in epoch_order(d,1,"easy_to_hard")],sorted(d))
        self.assertEqual([d[i] for i in epoch_order(d,1,"hard_to_easy")],sorted(d,reverse=True))
    def test_curriculum_invalid_schedule(self):
        with self.assertRaises(ValueError):epoch_order([1],0,"invalid")
    def test_curriculum_deterministic_equal_budget(self):
        a=curriculum_experiment(self.prepared,seeds=(11,23),epochs=2);b=curriculum_experiment(self.prepared,seeds=(11,23),epochs=2)
        self.assertEqual(a,b)
        self.assertEqual(len(a["runs"]),6)
        self.assertEqual({x["updates"] for x in a["runs"]},{6})
        for seed in (11,23):
            runs=[x for x in a["runs"] if x["seed"]==seed]
            self.assertEqual(len({x["initial_sha256"] for x in runs}),1)
            for run in runs:
                self.assertEqual(run["evaluation"]["n"],2)
                self.assertTrue(all(len(set(order))==3 for order in run["order_task_ids"]))
    def test_curriculum_invalid_bounds(self):
        with self.assertRaises(ValueError):curriculum_experiment(self.prepared,epochs=0)
    def test_curriculum_heldout_tamper(self):
        import shutil
        dest=self.root/"tampered";shutil.copytree(self.prepared,dest)
        with (dest/"evaluation_public.jsonl").open("a") as f:f.write("{}\n")
        with self.assertRaises(ValueError):curriculum_experiment(dest)
    def test_generalization_counts_and_pairs(self):
        r=generalization_experiment(self.registry,"1.0",self.root/"gen",seed_start=1000)
        self.assertEqual(r["groups"]["seen_family_new_seed"]["n"],6)
        self.assertEqual(r["groups"]["unseen_family"]["n"],2)
        self.assertEqual(r["groups"]["unseen_family_tighter_budget"]["n"],2)
        self.assertEqual(len(r["pairs"]),2)
        self.assertTrue(r["split_audit"]["accepted"])
        self.assertTrue(all(x["shared_tasks"]==2 for x in r["paired_constraint_shift"].values()))
        self.assertEqual(len(trajectory_export(r)),30)
    def test_ablation_known_corruption(self):
        r=ablation_experiment(self.paths[:3],self.root/"ablation")
        self.assertEqual(r["validation_gate"]["without_gate_bad_admitted"],3)
        self.assertEqual(r["validation_gate"]["with_gate_bad_admitted"],0)
        self.assertEqual(r["mutation"]["with_mutation_accepted"],3)
        self.assertEqual(r["hidden_cases"]["public_only_wrong_pass"],1)
        self.assertEqual(r["hidden_cases"]["full_wrong_pass"],0)
    def test_export_no_private(self):
        rows=public_rows(self.paths);self.assertEqual(len(rows),6)
        x=json.loads(rows[0]["public_prompt"])
        self.assertEqual(set(x),{"task","public_artifacts"})
        self.assertNotIn("private",x)
        self.assertFalse(any("reference.py" in x for x in x["public_artifacts"]))
    def test_export_duplicate_denied(self):
        with self.assertRaises(ValueError):public_rows([self.paths[0]]*2)
    def test_export_formats(self):
        rows=public_rows(self.paths[:2])
        for fmt in ("json","jsonl","csv","huggingface","instruction"):
            data,media,ext=render_export(rows,fmt)
            if fmt=="json":self.assertEqual(len(json.loads(data)),2)
            elif fmt=="csv":self.assertEqual(len(list(csv.DictReader(io.StringIO(data.decode())))),2)
            else:
                parsed=[json.loads(s) for s in data.splitlines()];self.assertEqual(len(parsed),2)
                if fmt=="instruction":self.assertTrue(all([m["role"] for m in x["messages"]]==["user"] for x in parsed))
    def test_export_csv_formula_neutralized(self):
        data,_,_=render_export([{"x":"=1+2"}],"csv")
        self.assertIn("'=1+2",data.decode())
    def test_parquet_roundtrip(self):
        try:import pyarrow.parquet as pq
        except ImportError:self.skipTest("optional pyarrow not installed")
        d,_,_=render_export(public_rows(self.paths[:2]),"parquet")
        self.assertEqual(pq.read_table(io.BytesIO(d)).num_rows,2)
    def test_export_manifest_digest(self):
        out=self.root/"export";m=export_dataset(self.paths[:2],out,"jsonl")
        self.assertEqual(hashlib.sha256((out/m["file"]).read_bytes()).hexdigest(),m["sha256"])

@unittest.skipUnless(WEB,"optional web dependencies not installed")
class APIReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.source=self.root/"catalog";self.source.mkdir()
        self.path=self.source/"task";generate_family("document.invoice_extract",51,self.path)
        self.ident=load_catalog(self.path)[0].task_id
        self.token="unit-test-token-only-do-not-use-"+"A"*20
        self.app=create_app(self.root/"workspace",token=self.token,source=self.source)
        self.client=TestClient(self.app);self.client.__enter__()
        self.h={"Authorization":"Bearer "+self.token}
    def tearDown(self):
        self.client.__exit__(None,None,None);self.temp.cleanup()
    def get(self,path):return self.client.get(path,headers=self.h)
    def post(self,path,d):return self.client.post(path,headers=self.h,json=d)
    def await_job(self,response):
        self.assertEqual(response.status_code,202,response.text)
        ident=response.json()["job_id"]
        for _ in range(200):
            r=self.get("/api/jobs/"+ident).json()
            if r["status"] not in ("queued","running"):return r
            time.sleep(.025)
        self.fail("job timeout")
    def test_dashboard_assets_and_csp(self):
        r=self.client.get("/");self.assertEqual(r.status_code,200);self.assertIn("Research workspace",r.text)
        self.assertIn("frame-ancestors 'none'",r.headers["content-security-policy"])
        self.assertEqual(self.client.get("/assets/dashboard.js").status_code,200)
    def test_auth_required(self):
        self.assertEqual(self.client.get("/api/tasks").status_code,401)
    def test_wrong_auth(self):
        self.assertEqual(self.client.get("/api/overview",headers={"Authorization":"Bearer bad"}).status_code,401)
    def test_host_and_origin(self):
        self.assertEqual(self.client.get("/health",headers={"Host":"attacker.example"}).status_code,400)
        self.assertEqual(self.client.get("/api/tasks",headers=self.h|{"Origin":"https://other.example"}).status_code,403)
    def test_public_overview(self):
        self.assertEqual(self.get("/api/overview").json()["tasks"],1)
    def test_pagination_validation(self):
        self.assertEqual(self.get("/api/tasks?limit=101").status_code,422)
        self.assertEqual(self.get("/api/tasks?offset=1").json()["items"],[])
    def test_domain_filter(self):
        self.assertEqual(self.get("/api/tasks?domain=bogus").json()["total"],0)
    def test_retrieval_public_only(self):
        d=self.get("/api/tasks/"+self.ident).json()
        self.assertEqual(d["task_id"],self.ident);self.assertFalse("oracle" in d or "private_artifacts" in d)
    def test_artifact_public_only(self):
        t,_=load_catalog(self.path);a=t.artifacts[0]
        r=self.get("/api/tasks/"+self.ident+"/artifact/"+a.path)
        self.assertEqual(r.status_code,200)
        self.assertEqual(hashlib.sha256(r.content).hexdigest(),a.sha256)
        self.assertEqual(self.get("/api/tasks/"+self.ident+"/artifact/private/evaluator.json").status_code,404)
    def test_unknown_id(self):
        self.assertEqual(self.get("/api/tasks/sf2-"+"0"*24).status_code,404)
    def test_traversal_id_denied(self):
        self.assertIn(self.post("/api/tasks/validate",{"task_id":"../../etc/passwd"}).status_code,(404,422))
    def test_schema_and_readiness(self):
        spec=self.client.get("/openapi.json").json()
        self.assertIn("LocalBearer",spec["components"]["securitySchemes"])
        self.assertFalse(self.get("/api/readiness").json()["network_providers_enabled"])
    def test_generate_validate_and_mutate(self):
        generated=self.await_job(self.post("/api/tasks/generate",{"family":"analytics.duplicate_events","seed":53}))
        self.assertEqual(generated["status"],"completed",generated)
        ident=generated["result"]["task_id"]
        v=self.await_job(self.post("/api/tasks/validate",{"task_id":ident}))
        self.assertTrue(v["result"]["accepted"])
        child=self.await_job(self.post("/api/tasks/mutate",{"task_id":ident,"operator":"tighten_budget","seed":4}))
        self.assertEqual(child["status"],"completed")
        self.assertNotEqual(child["result"]["task_id"],ident)
        self.assertEqual(self.get("/api/overview").json()["tasks"],3)
    def test_eval_job(self):
        r=self.await_job(self.post("/api/evaluate",{"task_id":self.ident}))
        self.assertEqual(r["status"],"completed")
        self.assertNotIn("trace",r["result"])
    def test_benchmark_job(self):
        r=self.await_job(self.post("/api/benchmarks",{"task_ids":[self.ident]}))
        self.assertEqual(r["status"],"completed")
        self.assertEqual(len(r["result"]["agents"]),3)
        self.assertEqual(len(self.get("/api/experiments").json()["items"]),1)
        ident=r["result"]["experiment_id"]
        self.assertEqual(len(self.get("/api/experiments/"+ident).json()["outcomes"]),3)
        self.assertEqual(len(self.get("/api/experiments/"+ident+"/trajectories").content.splitlines()),3)
    def test_publish_registry_job(self):
        r=self.await_job(self.post("/api/datasets/publish",{"task_ids":[self.ident],"version":"1.0"}))
        self.assertEqual(r["status"],"completed")
        self.assertEqual(self.get("/api/datasets").json()["active_version"],"1.0")
        self.assertEqual(self.await_job(self.post("/api/datasets/1.0/rollback",{}))["status"],"completed")
    def test_public_export_and_hash(self):
        r=self.post("/api/export",{"task_ids":[self.ident],"format":"jsonl"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(hashlib.sha256(r.content).hexdigest(),r.headers["x-content-sha256"])
        self.assertEqual(json.loads(r.content)["task_id"],self.ident)
    def test_duplicate_export(self):
        self.assertEqual(self.post("/api/export",{"task_ids":[self.ident,self.ident],"format":"jsonl"}).status_code,422)
    def test_request_strict_fields(self):
        self.assertEqual(self.post("/api/tasks/generate",{"family":"document.invoice_extract","seed":True}).status_code,422)
        self.assertEqual(self.post("/api/tasks/generate",{"family":"document.invoice_extract","seed":1,"path":"/etc/passwd"}).status_code,422)
    def test_unknown_family(self):
        self.assertEqual(self.post("/api/tasks/generate",{"family":"unsupported","seed":1}).status_code,422)
    def test_large_body_denied(self):
        r=self.client.post("/api/tasks/generate",headers=self.h,content=b"x"*65537)
        self.assertEqual(r.status_code,413)
    def test_no_prepared_training(self):
        self.assertEqual(self.post("/api/training/curriculum",{"epochs":1}).status_code,409)
    def test_report_allowlist(self):
        self.assertEqual(self.get("/api/reports/private").status_code,404)
    def test_failure_retry_once(self):
        r=self.await_job(self.post("/api/tasks/mutate",{"task_id":self.ident,"operator":"expand_cases","seed":1}))
        self.assertEqual(r["status"],"failed")
        r2=self.await_job(self.post("/api/jobs/"+r["id"]+"/retry",{}))
        self.assertEqual(r2["status"],"failed")
        self.assertEqual(self.post("/api/jobs/"+r["id"]+"/retry",{}).status_code,409)
    def test_rate_limit(self):
        with TestClient(create_app(self.root/"small",token=self.token,rate_limit=2)) as c:
            self.assertEqual(c.get("/api/overview",headers=self.h).status_code,200)
            self.assertEqual(c.get("/api/overview",headers=self.h).status_code,200)
            self.assertEqual(c.get("/api/overview",headers=self.h).status_code,429)
    def test_job_restart_recovery(self):
        db=self.root/"recovery.sqlite";j=Jobs(db,lambda a,p:{});j.close()
        with sqlite3.connect(db) as c:
            c.execute("INSERT INTO jobs VALUES('interrupted','test','{}','running',NULL,NULL,0,NULL)")
        j=Jobs(db,lambda a,p:{})
        try:self.assertEqual(j.get("interrupted")["status"],"failed")
        finally:j.close()
