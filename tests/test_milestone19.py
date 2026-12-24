"""Research metric, orchestration, tracking and DevOps regression tests."""
import contextlib
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from synthforge.agents import BaselineAgent,evaluate_bundle
from synthforge.trajectory import Action,StepAgent,LoopBudget,PreviewSQLPolicy
from synthforge.catalog import generate_family
from synthforge.catalog_validation import load_catalog,validate_catalog,score_catalog
from synthforge.quality_metrics import entropy,pair_indices,vectors,measure,external_vectors,expert_summary
from synthforge.calibration import wilson,isotonic_counts,calibrate
from synthforge.failures import classify,failure_report
from synthforge.experiments import ExperimentStore,dataset_identity
from synthforge.benchmark import AgentSpec,BenchmarkSpec,paired_compare,run_benchmark,estimate_cost,make_agent
from synthforge.devops_families import DEVOPS_FAMILIES
from synthforge.devops_policy import DevOpsPolicy
from synthforge.mutation import MutationStep,mutate_bundle
from synthforge.cli import main

class Scripted:
    label="test_policy"
    def __init__(self,*actions):self.actions=actions
    def step(self,task,obs):return self.actions[min(len(obs),len(self.actions)-1)]

def example(task_id,level,family,passed,agent="a",status="scored"):
    return {"task_id":task_id,"agent":agent,"family":family,"domain":"data_analytics",
            "declared_difficulty":level,"status":status,"proposal_kind":"sql",
            "score":None if passed is None else {"passed":passed,"score":float(passed),"reason":"correct" if passed else "incorrect row values or types"},
            "invalid_actions":0}

class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
    def bundle(self,family="analytics.duplicate_events",seed=1,name="task"):
        p=self.root/name;generate_family(family,seed,p);return p
    def run_cli(self,args):
        out=io.StringIO();err=io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):code=main(args)
        return code,out.getvalue(),err.getvalue()
    def test_ordered_trace_actual_preview(self):
        r=evaluate_bundle(self.bundle(),StepAgent(PreviewSQLPolicy()))
        self.assertTrue(r["score"]["passed"])
        self.assertEqual([e["sequence"] for e in r["trace"]],list(range(1,len(r["trace"])+1)))
        self.assertIn("sql_preview",[e["action"] for e in r["trace"]])
        self.assertEqual(r["trace"][-1]["action"],"grade")
    def test_trace_does_not_expose_raw_query_or_oracle(self):
        r=evaluate_bundle(self.bundle(),StepAgent(PreviewSQLPolicy()))
        serialized=json.dumps(r)
        self.assertNotIn("SELECT event_key",serialized)
        self.assertNotIn("reference_sql",serialized)
        self.assertNotIn("hidden_cases",serialized)
        self.assertGreaterEqual(r["agent_ms"],0)
    def test_public_path_rejection_recovery(self):
        q=PreviewSQLPolicy.QUERIES["analytics.duplicate_events"]
        r=evaluate_bundle(self.bundle(),StepAgent(Scripted(Action("read","../private/evaluator.json"),Action("submit",q,"sql"))))
        self.assertTrue(r["score"]["passed"]);self.assertEqual(r["invalid_actions"],1)
        self.assertNotIn("../private",json.dumps(r))
    def test_sql_write_rejected(self):
        p=self.bundle();db=p/"public/database.sqlite";before=db.read_bytes()
        r=evaluate_bundle(p,StepAgent(Scripted(Action("sql_preview","DELETE FROM events"),Action("abstain"))))
        self.assertEqual(r["status"],"abstained");self.assertEqual(r["invalid_actions"],1)
        self.assertEqual(db.read_bytes(),before)
    def test_preview_tool_limit(self):
        q="SELECT event_key FROM events"
        r=evaluate_bundle(self.bundle(),StepAgent(Scripted(Action("sql_preview",q),Action("sql_preview",q),Action("abstain"))))
        previews=[e for e in r["trace"] if e["action"]=="sql_preview"]
        self.assertEqual([e["status"] for e in previews],["ok","rejected"])
    def test_step_limit(self):
        r=evaluate_bundle(self.bundle(),StepAgent(Scripted(Action("read","schema.json")),budget=LoopBudget(max_steps=1)))
        self.assertEqual(r["reason"],"step_budget_exhausted");self.assertIsNone(r["score"])
    def test_loop_budget_validation(self):
        for kw in ({"max_steps":0},{"wall_ms":0},{"max_reads":True},{"max_edits":10}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):LoopBudget(**kw)
    def test_file_edit_immutable_and_docker_only(self):
        p=self.bundle("software.pagination")
        original=(p/"public/solution.py").read_bytes()
        source="def solve(payload): return []"
        with patch("synthforge.agents.score_isolated",return_value=(None,"docker_unavailable")) as isolated,patch("synthforge.agents.score_catalog") as local:
            r=evaluate_bundle(p,StepAgent(Scripted(Action("edit",source),Action("submit","","python"))))
            isolated.assert_called_once();local.assert_not_called()
        self.assertEqual(r["status"],"docker_unavailable");self.assertEqual((p/"public/solution.py").read_bytes(),original)
    def test_public_test_preview_no_fallback(self):
        p=self.bundle("software.pagination")
        from synthforge.docker_runner import Execution
        with patch("synthforge.trajectory.execute",return_value=Execution("docker_unavailable")) as docker:
            r=evaluate_bundle(p,StepAgent(Scripted(Action("edit","def solve(payload): return []"),Action("test_public"),Action("abstain"))))
            docker.assert_called_once()
        test=next(e for e in r["trace"] if e["action"]=="test_public")
        self.assertEqual(test["status"],"blocked")
    def test_wrong_submission_kind_rejected(self):
        r=evaluate_bundle(self.bundle(),StepAgent(Scripted(Action("submit","{}","json"),Action("abstain"))))
        self.assertEqual(r["invalid_actions"],1);self.assertIsNone(r["score"])
    def test_entropy_known_distribution(self):
        self.assertAlmostEqual(entropy({"a":1,"b":1})["bits"],1.0)
        self.assertEqual(entropy({"a":4})["normalized_observed_categories"],0)
    def test_pair_sample_unique_and_reproducible(self):
        x=pair_indices(200,75,3)
        self.assertEqual(len(set(x)),75);self.assertEqual(x,pair_indices(200,75,3));self.assertTrue(all(a<b<200 for a,b in x))
    def test_lexical_vector_normalized(self):
        import math
        v=vectors(["one two two","two three"])
        for x in v:self.assertAlmostEqual(math.sqrt(sum(n*n for n in x.values())),1)
    def test_metrics_duplicate_counts(self):
        p=self.bundle();r=measure([p,p])
        self.assertEqual(r["exact_duplicate_excess"],1)
        self.assertEqual(r["lexical_similarity"]["near_duplicate_pairs"],1)
        self.assertIsNone(r["semantic_embedding_similarity"]);self.assertIsNone(r["learnability"])
    def test_metrics_shuffle_detected_logically(self):
        p=self.bundle();child=self.root/"child"
        mutate_bundle(p,MutationStep(operator="shuffle_rows",seed=5),child)
        r=measure([p,child]);self.assertEqual(r["exact_duplicate_excess"],0);self.assertEqual(r["logical_duplicate_excess"],1)
    def test_metric_validation_rejects_tampered_input(self):
        p=self.bundle();q=self.bundle(seed=3,name="other")
        (q/"public/schema.json").write_text("{}")
        r=measure([p,q]);self.assertEqual(r["accepted_bundles"],1);self.assertEqual(r["rejected_bundles"],1)
    def test_embedding_external_vectors(self):
        p=self.bundle();q=self.bundle(seed=2,name="second")
        ids=[load_catalog(b)[0].task_id for b in (p,q)]
        r=measure([p,q],embeddings={"model":"user-supplied-fixture","vectors":{ids[0]:[1.0,0.0],ids[1]:[0.0,1.0]}})
        self.assertAlmostEqual(r["semantic_embedding_similarity"]["mean_cosine_distance"],1.0)
    def test_embedding_errors(self):
        for v in ([0.0,0.0],[float("nan"),2],["x",1],[]):
            with self.subTest(v=v),self.assertRaises(ValueError):external_vectors({"model":"x","vectors":{"id":v}},["id"])
    def test_expert_review_no_fabrication(self):
        self.assertIsNone(expert_summary([],{"x"})["mean_ratings"])
        ratings=dict(workflow=4,artifacts=5,constraints=3,domain_correctness=4)
        r=expert_summary([{"task_id":"x","reviewer":"reviewer-1","ratings":ratings}],{"x"})
        self.assertEqual(r["mean_ratings"]["artifacts"],5)
    def test_expert_duplicate_review_rejected(self):
        review={"task_id":"x","reviewer":"r","ratings":dict(workflow=4,artifacts=5,constraints=3,domain_correctness=4)}
        with self.assertRaises(ValueError):expert_summary([review,review],{"x"})
    def test_wilson_bounds(self):
        interval=wilson(0,10);self.assertAlmostEqual(interval[0],0);self.assertGreater(interval[1],0)
        self.assertIsNone(wilson(0,0))
    def test_isotonic_pool_violations(self):
        f=isotonic_counts({1:(1,4),2:(3,4),4:(0,2)})
        self.assertEqual(f,{1:.5,2:.5,4:0.0})
    def test_calibration_excludes_environment(self):
        rows=[example("a",2,"f1",True),example("b",3,"f2",None,status="docker_unavailable"),example("c",2,"f2",None,status="abstained")]
        r=calibrate(rows);self.assertEqual(r["usable_outcomes"],2);self.assertEqual(r["excluded_infrastructure_or_unscored"],1)
        self.assertEqual(r["levels"][1]["pass_fraction"],.5);self.assertIsNone(r["levels"][2]["pass_fraction"])
    def test_calibration_fold_excludes_whole_family(self):
        records=[example("a",1,"f1",True),example("b",1,"f1",True),example("c",2,"f2",False)]
        r=calibrate(records);self.assertEqual(r["leave_family_out"]["predictions"],0)
        self.assertEqual(r["leave_family_out"]["missing_level_predictions"],3)
    def test_calibration_prevents_duplicate_records(self):
        r=example("a",2,"f1",True)
        with self.assertRaises(ValueError):calibrate([r,r])
    def test_failure_distinguishes_environment_and_abstention(self):
        a=classify(example("x",2,"f1",None,status="docker_unavailable"))
        b=classify(example("y",2,"f1",None,status="abstained"))
        self.assertEqual(a["category"],"environment_blocked");self.assertEqual(b["category"],"incomplete_execution")
    def test_failure_observable_sql_rejected(self):
        r=example("x",2,"f1",False);r["score"]["reason"]="query rejected"
        self.assertEqual(classify(r)["category"],"sql_rejected")
    def test_failure_review_preserves_classification(self):
        r=example("x",2,"f1",False)
        review={"task_id":"x","agent":"a","reviewer":"alice","category":"missing_domain_knowledge","rationale":"external review fixture"}
        result=failure_report([r],[review])
        self.assertEqual(result["observations"][0]["category"],"incorrect_sql_result")
        self.assertEqual(result["observations"][0]["human_review"]["category"],"missing_domain_knowledge")
    def test_failure_review_unknown_task(self):
        r=example("x",2,"f1",False)
        with self.assertRaises(ValueError):failure_report([r],[{"task_id":"y","agent":"a","reviewer":"r","category":"success","rationale":"fixture"}])
    def test_dataset_identity_order_invariance(self):
        p=self.bundle();q=self.bundle(seed=2,name="second")
        self.assertEqual(dataset_identity([p,q]),dataset_identity([q,p]))
        with self.assertRaises(ValueError):dataset_identity([p,p])
    def tracker_setup(self):
        p=self.bundle();store=ExperimentStore(self.root/"exp.sqlite")
        r=evaluate_bundle(p,BaselineAgent());ident=store.create({"seed":42},dataset_identity([p]),[r["agent"]])
        return store,r,ident
    def test_tracker_persists_reopens(self):
        s,r,i=self.tracker_setup();s.record(i,r);s.finish(i)
        saved=ExperimentStore(s.path).report(i)
        self.assertEqual(saved["status"],"completed");self.assertEqual(saved["outcomes"],[r])
        self.assertEqual([x["action"] for x in saved["events"]],["created","outcome_recorded","completed"])
    def test_tracker_rejects_incomplete_finish(self):
        s,r,i=self.tracker_setup()
        with self.assertRaisesRegex(ValueError,"incomplete"):s.finish(i)
        s.finish(i,success=False);self.assertEqual(s.report(i)["status"],"failed")
    def test_tracker_rejects_duplicates_and_terminal(self):
        s,r,i=self.tracker_setup();s.record(i,r)
        with self.assertRaisesRegex(ValueError,"already"):s.record(i,r)
        s.finish(i)
        with self.assertRaisesRegex(ValueError,"not running"):s.record(i,r)
    def test_tracker_rejects_unknown_membership(self):
        s,r,i=self.tracker_setup();r["task_id"]="outside"
        with self.assertRaises(ValueError):s.record(i,r)
    def test_tracker_detects_payload_tamper(self):
        s,r,i=self.tracker_setup();s.record(i,r);s.finish(i)
        with sqlite3.connect(s.path) as con:con.execute("UPDATE outcomes SET payload='{}'")
        with self.assertRaisesRegex(ValueError,"integrity"):s.report(i)
    def test_tracker_detects_config_tamper(self):
        s,r,i=self.tracker_setup()
        with sqlite3.connect(s.path) as con:con.execute("UPDATE experiments SET config='{}'")
        with self.assertRaisesRegex(ValueError,"integrity"):s.report(i)
    def test_paired_compare_missing_and_reproducible(self):
        a=[example("a",2,"f1",False),example("b",3,"f2",True),example("c",3,"f3",None,status="docker_unavailable")]
        b=[example("a",2,"f1",True,agent="b"),example("b",3,"f2",True,agent="b"),example("c",3,"f3",True,agent="b")]
        r=paired_compare(a,b);self.assertEqual(r,paired_compare(a,b))
        self.assertEqual(r["paired_eligible"],2);self.assertEqual(r["omitted_unscored_pairs"],1)
        self.assertEqual(r["family_weighted_pass_difference_right_minus_left"],.5)
    def test_paired_compare_requires_identical_ids(self):
        with self.assertRaises(ValueError):paired_compare([example("a",2,"f",True)],[example("b",2,"f",True)])
    def test_provider_config_requires_opt_in(self):
        spec=AgentSpec(name="provider_fixture",kind="provider",provider="openai",model="mock-model",base_url="https://example.test/v1",key_env="TEST_KEY")
        with self.assertRaises(ValueError):make_agent(spec,allow_network=False,image="synthforge-worker:0.12")
    def test_cost_estimate_only_actual_usage_and_rates(self):
        spec=AgentSpec(name="provider_fixture",kind="provider",provider="openai",model="mock-model",base_url="https://example.test/v1",key_env="TEST_KEY",input_usd_per_million=1.0,output_usd_per_million=2.0,pricing_source="test fixture")
        self.assertIsNone(estimate_cost({"usage":None},spec))
        self.assertAlmostEqual(estimate_cost({"usage":{"input_tokens":1000,"output_tokens":500}},spec)["estimated_usd"],.002)
    def test_benchmark_two_controls_same_task_set(self):
        p=self.bundle();q=self.bundle("analytics.ranked_orders",1,"ranked")
        spec=BenchmarkSpec(name="fixture",seed=5,agents=(AgentSpec(name="base",kind="baseline"),AgentSpec(name="preview",kind="sql_preview")))
        store=ExperimentStore(self.root/"store.sqlite")
        r=run_benchmark([p,q],spec,store)
        self.assertEqual(r["comparison_kind"],"deterministic_controls_only")
        self.assertEqual(len(r["outcomes"]),4);self.assertEqual(r["paired"][0]["shared_tasks"],2)
        self.assertEqual(store.report(r["experiment_id"])["status"],"completed")
    def test_devops_offline_families_reference_wrong_report(self):
        for i,f in enumerate(DEVOPS_FAMILIES):
            with self.subTest(family=f):
                p=self.bundle(f,11,f"d{i}");t,_=load_catalog(p)
                self.assertEqual(t.domain,"devops_reliability");self.assertTrue(validate_catalog(p).accepted)
                self.assertFalse(score_catalog(p,"{}","json").passed)
                self.assertTrue(score_catalog(p,(p/"private/expected_output.json").read_text(),"json").passed)
    def test_devops_agent_public_only(self):
        p=self.bundle("devops.dependency_impact")
        r=evaluate_bundle(p,StepAgent(DevOpsPolicy()))
        self.assertTrue(r["score"]["passed"])
        self.assertEqual(r["trace"][0]["path"],"input.json")
    def test_devops_context_mutation_valid(self):
        p=self.bundle("devops.deployment_audit");q=self.root/"mut"
        mutate_bundle(p,MutationStep(operator="context_variant",seed=2),q)
        self.assertTrue(validate_catalog(q).accepted)
    def test_cli_metrics_and_trajectory(self):
        d=self.root/"dataset";d.mkdir()
        p=d/"task";generate_family("analytics.duplicate_events",4,p)
        code,out,_=self.run_cli(["metrics",str(d),"--per-family","1"])
        self.assertEqual(code,0);self.assertEqual(json.loads(out)["accepted_bundles"],1)
        code,out,_=self.run_cli(["trajectory",str(p)])
        self.assertEqual(code,0);self.assertTrue(json.loads(out)["score"]["passed"])
    def test_cli_benchmark_track_calibrate(self):
        d=self.root/"dataset";d.mkdir()
        generate_family("analytics.duplicate_events",4,d/"task")
        store=self.root/"store.sqlite";report=self.root/"report.json"
        code,out,err=self.run_cli(["benchmark",str(d),"--store",str(store),"--output",str(report)])
        self.assertEqual(code,0,err);exp=json.loads(out)["experiment_id"]
        code,out,_=self.run_cli(["experiments",str(store),"show","--id",exp])
        self.assertEqual(json.loads(out)["status"],"completed")
        code,out,_=self.run_cli(["calibrate",str(report),"--agent","deterministic_sql_preview_v1"])
        self.assertEqual(code,0);self.assertEqual(json.loads(out)["usable_outcomes"],1)

    def test_matched_mutation_diagnostic_shared_space(self):
        from synthforge.quality_metrics import mutation_pair_diagnostics
        p=self.bundle();q=self.root/"child"
        mutate_bundle(p,MutationStep(operator="shuffle_rows",seed=8),q)
        r=mutation_pair_diagnostics([p],[q])
        self.assertEqual(r["matched_pairs"],1)
        self.assertEqual(r["by_operator"]["shuffle_rows"]["logical_signature_changed"],0)
        self.assertAlmostEqual(r["by_operator"]["shuffle_rows"]["mean_shared_tfidf_cosine_distance"],0)

    def test_multistep_mock_provider_public_actions_usage(self):
        from synthforge.providers import ProviderActionAgent,ProviderConfig
        import os
        p=self.bundle();query=PreviewSQLPolicy.QUERIES["analytics.duplicate_events"]
        actions=iter([{"kind":"read","argument":"schema.json","submission":""},{"kind":"submit","argument":query,"submission":"sql"}])
        requests=[]
        def transport(url,headers,body,timeout):
            requests.append(body)
            prompt=json.loads(body["messages"][-1]["content"])
            self.assertNotIn("reference_sql",json.dumps(prompt));self.assertNotIn("private/evaluator",json.dumps(prompt))
            return {"choices":[{"finish_reason":"stop","message":{"content":json.dumps(next(actions))}}],
                    "usage":{"prompt_tokens":20,"completion_tokens":5},"model":"mock-snapshot"}
        with patch.dict(os.environ,{"TEST_KEY":"mock-secret"}):
            a=ProviderActionAgent(ProviderConfig("openai","mock","https://example.test/v1","TEST_KEY",max_tokens=64),allow_network=True,transport=transport,max_total_output_tokens=128)
            r=evaluate_bundle(p,a)
        self.assertTrue(r["score"]["passed"]);self.assertEqual(r["usage"],{"input_tokens":40,"output_tokens":10})
        self.assertEqual(len(requests),2);self.assertNotIn("mock-secret",json.dumps(r))
        self.assertIn("schema.json",json.dumps(requests[1]))

    def test_multistep_provider_reserves_budget_without_usage(self):
        from synthforge.providers import ProviderActionAgent,ProviderConfig
        import os
        p=self.bundle()
        calls=[]
        def transport(url,headers,body,timeout):
            calls.append(body)
            return {"content":[{"type":"text","text":json.dumps({"kind":"read","argument":"schema.json","submission":""})}],"stop_reason":"end_turn"}
        with patch.dict(os.environ,{"TEST_KEY":"mock"}):
            a=ProviderActionAgent(ProviderConfig("anthropic","fixture","https://example.test/v1","TEST_KEY",max_tokens=80),allow_network=True,transport=transport,max_total_output_tokens=100)
            r=evaluate_bundle(p,a)
        self.assertEqual([c["max_tokens"] for c in calls],[80,20])
        self.assertEqual(r["reason"],"provider_action_token_budget_exhausted")
        self.assertIsNone(r["usage"]);self.assertIsNone(r["score"])

    def test_mock_cross_provider_benchmark_integration(self):
        from synthforge.providers import ProviderAgent
        import os
        p=self.bundle();query=PreviewSQLPolicy.QUERIES["analytics.duplicate_events"]
        payload=json.dumps({"kind":"sql","candidate":query})
        a=AgentSpec(name="provider_mock_openai",kind="provider",provider="openai",model="mock-openai",base_url="https://example.test/v1",key_env="TEST_KEY")
        b=AgentSpec(name="provider_mock_anthropic",kind="provider",provider="anthropic",model="mock-anthropic",base_url="https://example.test/v1",key_env="TEST_KEY")
        spec=BenchmarkSpec(name="mock integration",seed=1,agents=(a,b))
        def factory(config,**kwargs):
            def transport(url,headers,body,timeout):
                if config.provider=="openai":
                    return {"choices":[{"finish_reason":"stop","message":{"content":payload}}],"usage":{"prompt_tokens":8,"completion_tokens":5}}
                return {"content":[{"type":"text","text":payload}],"stop_reason":"end_turn","usage":{"input_tokens":10,"output_tokens":7}}
            return ProviderAgent(config,allow_network=True,transport=transport)
        with patch.dict(os.environ,{"TEST_KEY":"mock"}),patch("synthforge.benchmark.ProviderAgent",side_effect=factory):
            result=run_benchmark([p],spec,ExperimentStore(self.root/"mock.sqlite"),allow_network=True)
        self.assertEqual(result["comparison_kind"],"provider_and_or_control")
        self.assertEqual(result["paired"][0]["paired_eligible"],1)
        self.assertEqual([a["provider_request_attempts"] for a in result["agents"]],[1,1])
        self.assertEqual([a["observed_input_tokens"] for a in result["agents"]],[8,10])
