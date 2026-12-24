import json
import os
import shutil
from pathlib import Path
from unittest.mock import patch
import unittest
import tempfile

from synthforge.catalog import generate_family
from synthforge.catalog_validation import load_catalog, validate_catalog
from synthforge.mutation import MutationStep, mutate_bundle, resolve_record
from synthforge.registry import publish, verify_snapshot, compare_versions, rollback, registry_status
from synthforge.agents import BaselineAgent, Proposal, PublicWorkspace, evaluate_bundle
from synthforge.docker_runner import docker_plan, preflight, execute, parse_outputs
from synthforge.providers import ProviderAgent, ProviderConfig


def make_sql(tmp_path):
    p=tmp_path/"sql";generate_family("analytics.duplicate_events",1,p);return p

def make_py(tmp_path):
    p=tmp_path/"py";generate_family("software.pagination",1,p);return p

class MutationRegistryRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tmp_path=Path(self.temp.name)
    def test_mutation_replays(self):
        tmp_path=self.tmp_path
        for operator,family in [
                ("reseed","sql"),("shuffle_rows","sql"),("context_variant","sql"),
                ("tighten_budget","sql"),("expand_cases","py"),
            ]:
            with self.subTest(operator=operator, family=family):
                tmp_path=Path(tempfile.mkdtemp(dir=self.tmp_path))
                parent=make_sql(tmp_path) if family=="sql" else make_py(tmp_path)
                child=tmp_path/"child";t=mutate_bundle(parent,MutationStep(operator=operator,seed=47),child)
                pt,_=load_catalog(parent);ct,cp=load_catalog(child)
                assert t.task_id==ct.task_id!=pt.task_id
                assert cp.lineage.parent_task_ids==(pt.task_id,)
                assert resolve_record(ct.family,cp.generation).task_id==ct.task_id
                assert validate_catalog(child).accepted and validate_catalog(parent).accepted

    def test_mutation_chain(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        a=tmp_path/"a";b=tmp_path/"b"
        t=mutate_bundle(sql,MutationStep(operator="reseed",seed=47),a)
        mutate_bundle(a,MutationStep(operator="context_variant",seed=3),b)
        _,pr=load_catalog(b)
        assert pr.lineage.parent_task_ids==(t.task_id,)
        assert len(pr.generation.parameters["steps"])==2
        assert validate_catalog(b).accepted

    def test_invalid_mutation(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        for operator,seed in [("expand_cases",2),("reseed",1)]:
            with self.subTest(operator=operator, seed=seed):
                with self.assertRaises(ValueError):mutate_bundle(sql,MutationStep(operator=operator,seed=seed),tmp_path/"bad")
                assert not (tmp_path/"bad").exists()

    def test_overwrite_mutation(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        with self.assertRaises(ValueError):mutate_bundle(sql,MutationStep(operator="reseed",seed=2),sql)

    def test_tampered_child(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        child=tmp_path/"child";mutate_bundle(sql,MutationStep(operator="reseed",seed=2),child)
        (child/"public/schema.json").write_text("{}")
        assert not validate_catalog(child).accepted

    def test_registry_roundtrip(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        py=make_py(tmp_path)
        reg=tmp_path/"registry";child=tmp_path/"child"
        mutate_bundle(sql,MutationStep(operator="reseed",seed=47),child)
        publish(reg,"1.0",(sql,py));publish(reg,"1.1",(child,py))
        assert verify_snapshot(reg,"1.0")["accepted"]
        assert verify_snapshot(reg,"1.1")["objects_verified"]==2
        diff=compare_versions(reg,"1.0","1.1")
        assert len(diff["added"])==len(diff["removed"])==diff["objects_reused"]==1
        assert rollback(reg,"1.0")=="1.0"
        assert registry_status(reg)=={"active_version":"1.0","versions":["1.0","1.1"],"object_count":3}

    def test_registry_duplicate(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        with self.assertRaisesRegex(ValueError,"duplicate"):publish(tmp_path/"reg","1.0",(sql,sql))

    def test_registry_logical_duplicate(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        child=tmp_path/"child";mutate_bundle(sql,MutationStep(operator="shuffle_rows",seed=9),child)
        with self.assertRaisesRegex(ValueError,"duplicate"):publish(tmp_path/"reg","1.0",(sql,child))

    def test_registry_missing_parent(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        child=tmp_path/"child";mutate_bundle(sql,MutationStep(operator="reseed",seed=9),child)
        with self.assertRaisesRegex(ValueError,"parent"):publish(tmp_path/"reg","1.0",(child,))

    def test_registry_split_invariant(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        reg=tmp_path/"reg";publish(reg,"1.0",(sql,),split_map={"analytics.duplicate_events":"train"})
        with self.assertRaisesRegex(ValueError,"split"):publish(reg,"1.1",(sql,),split_map={"analytics.duplicate_events":"test"})

    def test_registry_no_overwrite(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        reg=tmp_path/"reg";publish(reg,"1.0",(sql,))
        with self.assertRaises(FileExistsError):publish(reg,"1.0",(sql,))

    def test_registry_tamper(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        reg=tmp_path/"reg";snap=publish(reg,"1.0",(sql,))
        (reg/"objects"/snap.entries[0].object_id/"bundle/public/schema.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"validation"):verify_snapshot(reg,"1.0")

    def test_docker_plan(self):
        c=docker_plan()
        for flag in ("--network","none","--read-only","--cap-drop","ALL","--memory","--pids-limit","--pull=never","--user","65532:65532","no-new-privileges"):
            assert flag in c
        assert not any(x in c for x in ["--privileged","--volume","-v","--env","--mount"])

    def test_bad_docker_image(self):
        for image in ["--privileged","image;evil","", "a b"]:
            with self.subTest(image=image):
                with self.assertRaises(ValueError):docker_plan(image)

    def test_invalid_container_outputs(self):
        for raw in [b"[]",b'[{"ok":1}]',b'[{"ok":true}]',b'[{"ok":false,"value":0}]',b'[{"ok":true,"value":NaN}]',b'[{"ok":true,"value":1e999}]',b'[{"ok":false,"ok":false}]']:
            with self.subTest(raw=raw):
                assert parse_outputs(raw,1) is None

    def test_valid_container_outputs(self):
        assert parse_outputs(b'[{"ok":true,"value":3},{"ok":false}]',2)==[{"ok":True,"value":3},{"ok":False}]

    def test_docker_no_host_fallback(self):
        tmp_path=self.tmp_path
        py=make_py(tmp_path)
        task,_=load_catalog(py)
        with patch("synthforge.docker_runner.preflight",return_value={"available":False}),patch("subprocess.Popen") as popen:
            assert execute("def solve(x):return x",[{}],task.resource_budget).status=="docker_unavailable"
            popen.assert_not_called()

    @unittest.skipIf(not preflight()["available"], "trusted Docker worker not available")
    def test_live_docker_worker(self):
        tmp_path=self.tmp_path
        py=make_py(tmp_path)
        task,_=load_catalog(py)
        r=execute("def solve(x):return x['a']", [{"a":3}],task.resource_budget)
        assert r.status=="completed" and r.outputs==[{"ok":True,"value":3}] and r.cleanup_confirmed

    def test_public_workspace(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        task,_=load_catalog(sql);ws=PublicWorkspace(sql/"public",task,max_reads=1)
        with self.assertRaises(ValueError):ws.read_text("../private/evaluator.json")
        with self.assertRaises(ValueError):ws.read_text("database.sqlite")
        assert ws.read_text("schema.json")
        with self.assertRaises(ValueError):ws.read_text("events.csv")

    def test_public_read_bytes(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        task,_=load_catalog(sql)
        with self.assertRaises(ValueError):PublicWorkspace(sql/"public",task,max_bytes=1).read_text("schema.json")

    def test_baseline_sql(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        result=evaluate_bundle(sql,BaselineAgent())
        assert result["score"]["passed"] and result["usage"] is None and result["trace"][0]["path"]=="schema.json"

    def test_baseline_starter(self):
        tmp_path=self.tmp_path
        py=make_py(tmp_path)
        result=evaluate_bundle(py,BaselineAgent())
        assert result["status"]=="scored_trusted_starter_control" and not result["score"]["passed"]

    def test_untrusted_agent_never_local(self):
        tmp_path=self.tmp_path
        py=make_py(tmp_path)
        class Agent:
            label="custom"
            def propose(self,workspace):
                assert not (workspace._root/"private").exists()
                return Proposal("python","def solve(x):return 0")
        with patch("synthforge.agents.score_isolated",return_value=(None,"docker_unavailable")) as docker,patch("synthforge.agents.score_catalog") as local:
            result=evaluate_bundle(py,Agent())
            assert result["score"] is None and result["status"]=="docker_unavailable"
            docker.assert_called_once();local.assert_not_called()

    def test_mock_provider_public_only(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        env=patch.dict(os.environ,{},clear=False)
        env.start();self.addCleanup(env.stop)
        for provider in ["openai","anthropic"]:
            with self.subTest(provider=provider):
                os.environ["TEST_KEY"]="mock-secret"
                content=json.dumps({"kind":"sql","candidate":"SELECT event_key,event_type,count(1) duplicate_count FROM events GROUP BY 1,2 HAVING count(1)>1 ORDER BY 1,2"})
                def transport(url,headers,body,timeout):
                    assert "mock-secret" not in json.dumps(body)
                    prompt=json.loads(body["messages"][-1]["content"])
                    assert "private" not in prompt and "database.sqlite" not in prompt["public_artifacts"]
                    assert "reference_sql" not in json.dumps(prompt) and "generator_id" not in json.dumps(prompt)
                    if provider=="openai":
                        assert url.endswith("/chat/completions") and headers["Authorization"]=="Bearer mock-secret"
                        return {"choices":[{"finish_reason":"stop","message":{"content":content}}],"usage":{"prompt_tokens":21,"completion_tokens":7}}
                    assert url.endswith("/messages") and headers["x-api-key"]=="mock-secret"
                    return {"content":[{"type":"text","text":content}],"stop_reason":"end_turn","usage":{"input_tokens":21,"output_tokens":7}}
                result=evaluate_bundle(sql,ProviderAgent(ProviderConfig(provider,"mock-model","https://example.test/v1","TEST_KEY"),allow_network=True,transport=transport))
                assert result["score"]["passed"] and result["usage"]=={"input_tokens":21,"output_tokens":7}
                assert "mock-secret" not in json.dumps(result)

    def test_provider_config_rejects(self):
        for base in ["http://example.com/v1","https://x:y@example.com","https://example.com?v=1"]:
            with self.subTest(base=base):
                with self.assertRaises(ValueError):ProviderConfig("openai","m",base)

    def test_provider_opt_in(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        env=patch.dict(os.environ,{},clear=False)
        env.start();self.addCleanup(env.stop)
        os.environ["TEST_KEY"]="mock"
        with patch("synthforge.providers.http_transport") as t:
            r=evaluate_bundle(sql,ProviderAgent(ProviderConfig("openai","mock","https://example.test/v1","TEST_KEY"),transport=t))
            t.assert_not_called();assert r["status"]=="abstained"

    def test_provider_rejects_bad_response(self):
        tmp_path=self.tmp_path
        sql=make_sql(tmp_path)
        env=patch.dict(os.environ,{},clear=False)
        env.start();self.addCleanup(env.stop)
        for response in [
                {"choices":[{"finish_reason":"length","message":{"content":"{}"}}]},
                {"choices":[{"finish_reason":"stop","message":{"content":"not JSON"}}]},
                {"choices":[{"finish_reason":"stop","message":{"content":'{"kind":"python","kind":"sql","candidate":"x"}'}}]},
            ]:
            with self.subTest(response=response):
                os.environ["TEST_KEY"]="mock"
                r=evaluate_bundle(sql,ProviderAgent(ProviderConfig("openai","mock","https://example.test/v1","TEST_KEY"),allow_network=True,transport=lambda *a:response))
                assert r["status"]=="abstained" and r["score"] is None


    def test_registry_snapshot_tamper(self):
        sql=make_sql(self.tmp_path); reg=self.tmp_path/"registry"
        publish(reg,"1.0",(sql,))
        path=reg/"versions/1.0/snapshot.json"
        data=json.loads(path.read_text());data["dataset_id"]="corrupted.dataset"
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError,"checksum"):
            verify_snapshot(reg,"1.0")

    def test_docker_process_paths_simulated(self):
        # Real subprocess for pipe/timeout behavior, no candidate source executed;
        # Docker command, daemon cleanup and availability are simulated here.
        import sys, subprocess
        py=make_py(self.tmp_path); task,_=load_catalog(py)
        real_popen=subprocess.Popen
        scenarios=[
            ("print('[{\"ok\":true,\"value\":3}]')", "completed", True),
            ("import time; time.sleep(3)", "timeout", True),
            ("print('x'*2100000)", "output_limit", True),
            ("print('not JSON')", "invalid_output", True),
            ("print('[{\"ok\":false}]')", "cleanup_unconfirmed", False),
            ("raise SystemExit(2)", "execution_failed", True),
        ]
        for script,status,cleanup in scenarios:
            with self.subTest(status=status):
                def launch(cmd,**kwargs):
                    return real_popen([sys.executable,"-c",script],**kwargs)
                def cleanup_cmd(cmd,**kwargs):
                    return subprocess.CompletedProcess(cmd,0,b"" if cleanup else b"container-id",b"")
                budget=task.resource_budget.model_copy(update={"wall_time_ms":200})
                with patch("synthforge.docker_runner.preflight",return_value={"available":True}), patch("synthforge.docker_runner.subprocess.Popen",side_effect=launch), patch("synthforge.docker_runner.subprocess.run",side_effect=cleanup_cmd) as cleanup_call:
                    result=execute("def solve(x):return 3",[{}],budget)
                    self.assertEqual(result.status,status)
                    self.assertEqual(cleanup_call.call_count,2)
                    self.assertEqual(result.cleanup_confirmed,cleanup)
