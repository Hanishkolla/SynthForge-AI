"""Regression cases for concrete post-release defects and operational safety."""
from __future__ import annotations
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from synthforge.catalog import generate_family,blueprint,budget_for
from synthforge.catalog_validation import load_catalog,validate_catalog,score_catalog
from synthforge.general_scoring import python_outputs
from synthforge.scoring import run_query,QueryRejected
from synthforge.json_utils import strict_loads
from synthforge.registry import publish
from synthforge.training import prepare_training,load_prepared,verify_prepared_registry
from synthforge.experiments import ExperimentStore,dataset_identity
from synthforge.local_lock import LocalLock

try:
    from fastapi.testclient import TestClient
    from synthforge.api import create_app
    WEB=True
except ImportError:WEB=False


class PreparedBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.root=Path(cls.temp.name)
        cls.paths=[];split={}
        for i,(family,role) in enumerate([("analytics.duplicate_events","train"),("document.invoice_extract","train"),
                                      ("software.pagination","validation"),("ai.tool_routing","evaluation")]):
            p=cls.root/f"task{i}";generate_family(family,20+i,p);cls.paths.append(p);split[family]=role
        cls.registry=cls.root/"registry";publish(cls.registry,"1.0",tuple(cls.paths),split_map=split)
        cls.prepared=cls.root/"prepared";prepare_training(cls.registry,"1.0",cls.prepared,allow_review_flags=True)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def copy(self):
        p=self.root/self._testMethodName;shutil.copytree(self.prepared,p);return p
    def rewrite(self,p,split,mutator):
        mpath=p/"manifest.json";manifest=json.loads(mpath.read_text(encoding="utf-8"))
        f=p/manifest["records"][split]["file"];rows=[json.loads(line) for line in f.read_text(encoding="utf-8").splitlines()]
        mutator(rows)
        f.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
        manifest["records"][split]["sha256"]=hashlib.sha256(f.read_bytes()).hexdigest()
        mpath.write_text(json.dumps(manifest),encoding="utf-8")
    def test_verified_original(self):
        _,rows=verify_prepared_registry(self.prepared,self.registry,"1.0")
        self.assertEqual({k:len(v) for k,v in rows.items()},{"train":2,"validation":1,"evaluation":1})
    def test_heldout_prompt_substitution_rejected_even_with_updated_checksum(self):
        p=self.copy();held=json.loads((p/"evaluation_public.jsonl").read_text(encoding="utf-8").splitlines()[0])
        self.rewrite(p,"train",lambda rows:rows[0]["messages"].__setitem__(1,held["messages"][1]))
        with self.assertRaisesRegex(ValueError,"embedded public task mismatch"):load_prepared(p)
    def test_rewritten_artifact_rejected(self):
        p=self.copy()
        def mutate(rows):
            row=rows[0];prompt=json.loads(row["messages"][1]["content"]);k=next(iter(prompt["public_artifacts"]));prompt["public_artifacts"][k]+=" altered"
            row["messages"][1]["content"]=json.dumps(prompt)
        self.rewrite(p,"train",mutate)
        with self.assertRaisesRegex(ValueError,"artifact checksum"):load_prepared(p)
    def test_evaluation_extra_field_rejected(self):
        p=self.copy();self.rewrite(p,"evaluation",lambda rows:rows[0].update({"answer":"forged"}))
        with self.assertRaises(ValueError):load_prepared(p)
    def test_wrong_target_kind_rejected(self):
        p=self.copy();self.rewrite(p,"train",lambda rows:rows[0]["messages"][2].update({"content":json.dumps({"kind":"abstain","candidate":"bad"})}))
        with self.assertRaisesRegex(ValueError,"target contract"):load_prepared(p)
    def test_source_registry_rejects_forged_target(self):
        p=self.copy()
        def mutate(rows):
            row=next(r for r in rows if r["family"]=="analytics.duplicate_events")
            row["messages"][2]["content"]=json.dumps({"kind":"sql","candidate":"SELECT 1"})
        self.rewrite(p,"train",mutate)
        load_prepared(p) # shape is valid; the source registry must detect semantic changes
        with self.assertRaisesRegex(ValueError,"differs from verified source registry"):verify_prepared_registry(p,self.registry,"1.0")
    def test_audit_split_counts_rejected(self):
        p=self.copy();m=p/"manifest.json";r=json.loads(m.read_text(encoding="utf-8"));r["contamination_audit"]["split_counts"]["train"]=77;m.write_text(json.dumps(r),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"audit membership"):load_prepared(p)
    def test_audit_unreviewed_flags_rejected(self):
        p=self.copy();m=p/"manifest.json";r=json.loads(m.read_text(encoding="utf-8"));r["contamination_audit"]["review_flagged_pairs"]=1;r["review_flags_explicitly_allowed"]=False;m.write_text(json.dumps(r),encoding="utf-8")
        with self.assertRaises(ValueError):load_prepared(p)
    def test_duplicate_json_and_overflow_rejected(self):
        for raw in ('{"a":1,"a":2}','{"a":1e999}','{"a":NaN}',b'\xff'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):strict_loads(raw)


class ExecutionHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
    def tearDown(self):self.temp.cleanup()
    def test_sql_invalid_unicode_fails_closed(self):
        db=self.root/"test.db";sqlite3.connect(db).close()
        with self.assertRaises(QueryRejected):run_query(db,"SELECT '\ud800'")
    def test_sql_corrupt_database_fails_closed(self):
        db=self.root/"test.db";db.write_bytes(b"not a database")
        with self.assertRaises(QueryRejected):run_query(db,"SELECT name FROM sqlite_master")
    def test_sql_aggregate_result_bytes(self):
        db=self.root/"test.db"
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE input_table(value TEXT)")
            con.executemany("INSERT INTO input_table VALUES(?)",[("x"*800000,)]*3)
        with self.assertRaisesRegex(QueryRejected,"byte limit"):run_query(db,"SELECT value FROM input_table",allowed_columns={"input_table":{"value",""}})
    def test_python_output_cap(self):
        budget=budget_for(blueprint("software.pagination",1))
        self.assertIsNone(python_outputs("def solve(p): return 'x'*2100000",[{}],budget,trusted=True))
    def test_python_invalid_surrogate_source(self):
        budget=budget_for(blueprint("software.pagination",1))
        self.assertIsNone(python_outputs("def solve(p): return '\ud800'",[{}],budget,trusted=True))
    def test_python_timeout_process_group(self):
        budget=budget_for(blueprint("software.pagination",1)).model_copy(update={"wall_time_ms":150})
        start=time.monotonic()
        self.assertIsNone(python_outputs("def solve(p):\n    while True: pass",[{}],budget,trusted=True))
        self.assertLess(time.monotonic()-start,3)
    def test_nonfinite_json_candidate_rejected(self):
        p=self.root/"task";generate_family("ai.tool_routing",4,p)
        self.assertFalse(score_catalog(p,'{"unused":1e999}',"json").passed)
    def test_workspace_lock_exclusive_and_releases(self):
        path=self.root/".lock";first=LocalLock(path)
        try:
            with self.assertRaisesRegex(ValueError,"already in use"):LocalLock(path)
        finally:first.close()
        again=LocalLock(path);again.close()
    def test_experiment_recovery(self):
        p=self.root/"task";generate_family("document.invoice_extract",42,p)
        store=ExperimentStore(self.root/"exp.sqlite");ident=store.create({"run":"test"},dataset_identity([p]),["baseline"])
        self.assertEqual(store.recover_interrupted(),1)
        self.assertEqual(store.report(ident)["status"],"failed")
        self.assertEqual(store.recover_interrupted(),0)


@unittest.skipUnless(WEB,"optional API dependencies unavailable")
class WorkspaceHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.source=self.root/"source";self.source.mkdir()
        self.token="test-hardening-token-not-for-production";self.headers={"Authorization":"Bearer "+self.token}
        self.bundle=self.source/"task";generate_family("document.invoice_extract",11,self.bundle)
        self.ident=load_catalog(self.bundle)[0].task_id
    def tearDown(self):self.temp.cleanup()
    def client(self,**kwargs):
        return TestClient(create_app(self.root/"workspace",token=self.token,source=self.source,**kwargs))
    def get(self,c,path):return c.get(path,headers=self.headers)
    def regenerate(self,c):
        r=c.post("/api/tasks/generate",headers=self.headers,json={"family":"document.invoice_extract","seed":11})
        self.assertEqual(r.status_code,202,r.text)
        for _ in range(200):
            job=self.get(c,"/api/jobs/"+r.json()["job_id"]).json()
            if job["status"] not in ("queued","running"):
                self.assertEqual(job["status"],"completed",job);return
            time.sleep(.02)
        self.fail("job timeout")
    def corrupt(self): (self.bundle/"public/input.json").write_text("bad",encoding="utf-8")
    def test_corrupt_source_excluded_and_regenerates(self):
        self.corrupt()
        with self.client() as c:
            self.assertEqual(self.get(c,"/api/overview").json()["tasks"],0)
            self.assertEqual(self.get(c,"/api/quarantine").json()["total"],1)
            self.regenerate(c)
            self.assertEqual(self.get(c,"/api/tasks/"+self.ident).status_code,200)
            self.assertEqual((self.bundle/"public/input.json").read_text(),"bad")
    def test_source_corrupted_after_start_regenerates(self):
        with self.client() as c:
            self.corrupt()
            self.assertEqual(self.get(c,"/api/tasks/"+self.ident).status_code,409)
            self.regenerate(c)
            self.assertEqual(self.get(c,"/api/tasks/"+self.ident).status_code,200)
    def test_duplicate_identical_workspace_source_accepted(self):
        tasks=self.root/"workspace"/"tasks";tasks.mkdir(parents=True);shutil.copytree(self.bundle,tasks/self.ident)
        with self.client() as c:self.assertEqual(self.get(c,"/api/overview").json()["tasks"],1)
    def test_workspace_rejects_second_owner(self):
        with self.client() as c:
            with self.assertRaisesRegex(ValueError,"already in use"):create_app(self.root/"workspace",source=self.source,token=self.token)
        with self.client() as c:self.assertEqual(self.get(c,"/api/overview").status_code,200)
    def test_workspace_source_overlap_denied(self):
        with self.assertRaisesRegex(ValueError,"separate"):create_app(self.source/"work",source=self.source,token=self.token)
    def test_body_content_length_mismatch_rejected(self):
        with self.client() as c:
            r=c.post("/api/tasks/generate",headers=self.headers|{"Content-Length":"1"},json={"family":"document.invoice_extract","seed":11})
            self.assertEqual(r.status_code,413)
    def test_body_duplicate_auth_denied(self):
        with self.client() as c:
            r=c.post("/api/tasks/generate",headers=[("Authorization","Bearer "+self.token),("Authorization","Bearer "+self.token)],json={"family":"document.invoice_extract","seed":11})
            self.assertEqual(r.status_code,401)
    def test_invalid_report_returns_structured_error(self):
        reports=self.root/"reports";reports.mkdir();(reports/"curriculum.json").write_text('{"malformed":true}',encoding="utf-8")
        with self.client(reports=reports) as c:
            r=self.get(c,"/api/reports/curriculum");self.assertEqual(r.status_code,409);self.assertIn("error",r.json())
    def test_duplicate_json_write_rejected(self):
        with self.client() as c:
            raw='{"family":"document.invoice_extract","seed":1,"seed":11}'
            r=c.post("/api/tasks/generate",headers=self.headers|{"Content-Type":"application/json"},content=raw)
            self.assertEqual(r.status_code,422)
    def test_bad_prepared_readiness(self):
        prepared=self.root/"bad-prepared";prepared.mkdir()
        with self.client(prepared=prepared) as c:
            r=self.get(c,"/api/readiness").json()
            self.assertTrue(r["prepared_configured"]);self.assertFalse(r["prepared_ready"])
            self.assertEqual(c.post("/api/training/curriculum",headers=self.headers,json={"epochs":1}).status_code,409)
    def test_unauthenticated_oversized_request_denied_before_body(self):
        with self.client() as c:
            r=c.post("/api/tasks/generate",content=b"x"*70000);self.assertEqual(r.status_code,401)
