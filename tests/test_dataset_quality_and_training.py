"""Domain, advanced mutation, contamination, reward, improvement and SFT tests."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from synthforge.catalog import generate_family
from synthforge.catalog_validation import load_catalog,validate_catalog,score_catalog
from synthforge.document_families import DOCUMENT_FAMILIES
from synthforge.ai_families import AI_FAMILIES
from synthforge.mutation import MutationStep,mutate_bundle,compose_bundles
from synthforge.registry import logical_fingerprint,publish,verify_snapshot,registry_status,rollback
from synthforge.contamination import audit_splits,ancestry
from synthforge.adversarial import run_reward_hacking
from synthforge.improvement import improve
from synthforge.training import prepare_training,load_prepared,low_rank_smoke,training_preflight,lora_train,local_model_identity
from synthforge.cli import main

class DatasetQualityTrainingTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.n=0
    def bundle(self,family,seed=1):
        self.n+=1;p=self.root/f"b{self.n}";generate_family(family,seed,p);return p
    def cli(self,args):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):code=main(args)
        return code,out.getvalue(),err.getvalue()
    def expected(self,p):return json.loads((p/"private/expected_output.json").read_text())
    def test_document_text_artifacts_match_input(self):
        for family in DOCUMENT_FAMILIES:
            with self.subTest(family=family):
                p=self.bundle(family)
                data=json.loads((p/"public/input.json").read_text())
                for doc in data["documents"]:
                    self.assertEqual((p/"public/documents"/(doc["doc_id"]+".txt")).read_text(),doc["text"])
                self.assertTrue(validate_catalog(p).accepted)
    def test_invoice_discrepancy_sign(self):
        p=self.bundle(DOCUMENT_FAMILIES[0]);rows=self.expected(p)["invoices"]
        self.assertTrue(any(x["difference_cents"]<0 for x in rows))
        for x in rows:self.assertEqual(x["difference_cents"],x["total_cents"]-x["declared_cents"])
    def test_invoice_wrong_declared_total_rejected(self):
        p=self.bundle(DOCUMENT_FAMILIES[0]);r=self.expected(p)
        for row in r["invoices"]:row["total_cents"]=row["declared_cents"];row["difference_cents"]=0
        self.assertFalse(score_catalog(p,json.dumps(r),"json").passed)
    def test_table_normalizes_repeated_sku(self):
        p=self.bundle(DOCUMENT_FAMILIES[1]);rows=self.expected(p)["items"]
        self.assertEqual([x["sku"] for x in rows],["A","B","C"])
        self.assertGreater(rows[0]["quantity"],4)
    def test_purchase_reconciliation_missing_counterpart(self):
        p=self.bundle(DOCUMENT_FAMILIES[2]);rows=self.expected(p)["exceptions"]
        z=next(x for x in rows if x["sku"]=="Z")
        self.assertEqual((z["ordered"],z["received"],z["difference"]),(0,2,-2))
    def test_document_classification_precedence(self):
        p=self.bundle(DOCUMENT_FAMILIES[3]);rows=self.expected(p)["labels"]
        self.assertEqual(rows[1]["label"],"invoice");self.assertEqual(rows[-1]["label"],"other")
    def test_policy_excludes_newer_draft_and_tie(self):
        p=self.bundle(DOCUMENT_FAMILIES[4])
        self.assertTrue(all(x["version"]==2 and x["doc_id"].endswith("-2") for x in self.expected(p)["policies"]))
    def test_ai_retrieval_tie_and_repeated_tokens(self):
        p=self.bundle(AI_FAMILIES[0],1)
        self.assertEqual([x["passage_id"] for x in self.expected(p)["retrieved"]],["D1","D2","D5","D3"])
    def test_ai_context_budget_skip_continue(self):
        p=self.bundle(AI_FAMILIES[1],2)
        result=self.expected(p);data=json.loads((p/"public/input.json").read_text())
        self.assertNotIn("C2",result["selected_ids"]);self.assertNotIn("C3",result["selected_ids"])
        self.assertIn("C5",result["selected_ids"]);self.assertEqual(result["used_tokens"]+result["remaining_tokens"],data["token_budget"])
    def test_ai_tool_routing_denies_write_even_approved(self):
        p=self.bundle(AI_FAMILIES[2]);routes={x["request_id"]:x["tool"] for x in self.expected(p)["routes"]}
        self.assertEqual(routes["R2"],"abstain");self.assertEqual(routes["R3"],"update");self.assertEqual(routes["R1"],"audit")
    def test_ai_evidence_bool_not_integer(self):
        p=self.bundle(AI_FAMILIES[3]);r={x["claim_id"]:x["status"] for x in self.expected(p)["audit"]}
        self.assertEqual(r["C3"],"contradicted");self.assertEqual(r["C4"],"missing_source");self.assertEqual(r["C5"],"missing_field")
    def test_structured_response_seeds_have_unique_public_content(self):
        from synthforge.catalog_validation import content_fingerprint
        fingerprints=[content_fingerprint(load_catalog(self.bundle(AI_FAMILIES[4],s))[0]) for s in range(8)]
        self.assertEqual(len(set(fingerprints)),8)
    def test_document_layout_logical_fingerprint(self):
        p=self.bundle(DOCUMENT_FAMILIES[0]);q=self.root/"layout"
        mutate_bundle(p,MutationStep(operator="alternate_invoice_layout",seed=3),q)
        self.assertTrue(validate_catalog(q).accepted);self.assertEqual(self.expected(p),self.expected(q))
        self.assertEqual(logical_fingerprint(*load_catalog(p)),logical_fingerprint(*load_catalog(q)))
        self.assertNotEqual((p/"public/input.json").read_bytes(),(q/"public/input.json").read_bytes())
    def test_document_permutation_logical_fingerprint(self):
        p=self.bundle(DOCUMENT_FAMILIES[1]);q=self.root/"perm"
        mutate_bundle(p,MutationStep(operator="permute_inputs",seed=1),q)
        self.assertTrue(validate_catalog(q).accepted);self.assertEqual(self.expected(p),self.expected(q))
        self.assertEqual(logical_fingerprint(*load_catalog(p)),logical_fingerprint(*load_catalog(q)))
    def test_noise_injection_preserves_answer(self):
        p=self.bundle(AI_FAMILIES[0]);q=self.root/"noise"
        mutate_bundle(p,MutationStep(operator="inject_distractor",seed=7),q)
        self.assertEqual(self.expected(p),self.expected(q));self.assertTrue(validate_catalog(q).accepted)
        self.assertNotEqual(logical_fingerprint(*load_catalog(p)),logical_fingerprint(*load_catalog(q)))
    def test_unsupported_distractor_rejected(self):
        p=self.bundle(DOCUMENT_FAMILIES[3]);q=self.root/"invalid"
        with self.assertRaises(ValueError):mutate_bundle(p,MutationStep(operator="inject_distractor",seed=1),q)
        self.assertFalse(q.exists())
    def test_advanced_mutation_wrong_family_rejected(self):
        p=self.bundle("analytics.duplicate_events")
        with self.assertRaises(ValueError):mutate_bundle(p,MutationStep(operator="alternate_invoice_layout",seed=1),self.root/"invalid")
    def test_composition_two_parents_and_exact_solution(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[0]);q=self.root/"comp"
        t=compose_bundles(a,b,q)
        _,private=load_catalog(q)
        self.assertEqual(private.lineage.parent_task_ids,(load_catalog(a)[0].task_id,load_catalog(b)[0].task_id))
        self.assertEqual(private.generation.method,"composition");self.assertTrue(validate_catalog(q).accepted)
        self.assertEqual(self.expected(q),{"left":self.expected(a),"right":self.expected(b)})
        self.assertFalse(score_catalog(q,json.dumps({"left":self.expected(a)}),"json").passed)
    def test_composition_rejects_same_family(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(DOCUMENT_FAMILIES[0],3)
        with self.assertRaises(ValueError):compose_bundles(a,b,self.root/"invalid")
    def test_composition_rejects_python_parent(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[4])
        with self.assertRaises(ValueError):compose_bundles(a,b,self.root/"invalid")
    def test_composition_nested_disallowed(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[0]);q=self.root/"comp"
        compose_bundles(a,b,q)
        with self.assertRaises(ValueError):compose_bundles(q,b,self.root/"nested")
    def test_composition_replay_tamper(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[0]);q=self.root/"comp"
        compose_bundles(a,b,q);p=q/"public/input.json";p.write_text("{}")
        self.assertFalse(validate_catalog(q).accepted)
    def test_registry_rejects_cross_split_composition(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[0]);q=self.root/"comp";compose_bundles(a,b,q)
        mapping={DOCUMENT_FAMILIES[0]:"train",AI_FAMILIES[0]:"train","composition.report_pair":"evaluation"}
        with self.assertRaisesRegex(ValueError,"lineage"):publish(self.root/"reg","1.0",(a,b,q),split_map=mapping)
    def test_contamination_detects_same_id_and_ancestry(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);q=self.root/"layout"
        mutate_bundle(a,MutationStep(operator="alternate_invoice_layout",seed=3),q)
        r=audit_splits({"train":[a],"evaluation":[a,q]})
        self.assertFalse(r["accepted"]);self.assertEqual(r["blocked_pairs"],2)
        self.assertEqual(r["counts"]["logical_signature"],2);self.assertEqual(r["counts"]["same_task"],1)
    def test_contamination_detects_composed_parent(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[0]);q=self.root/"comp";compose_bundles(a,b,q)
        r=audit_splits({"train":[a],"evaluation":[q]})
        self.assertFalse(r["accepted"]);self.assertEqual(r["counts"]["family_or_ancestor_family_overlap"],1)
        self.assertEqual(r["counts"]["shared_ancestry"],1)
    def test_contamination_detects_family_even_different_seed(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(DOCUMENT_FAMILIES[0],4)
        r=audit_splits({"train":[a],"validation":[b]});self.assertFalse(r["accepted"]);self.assertEqual(r["counts"]["family_or_ancestor_family_overlap"],1)
    def test_contamination_clean_partition(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[1])
        r=audit_splits({"train":[a],"evaluation":[b]});self.assertTrue(r["accepted"]);self.assertEqual(r["cross_split_pairs_checked"],1)
    def test_contamination_external_embedding_review_only(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[1]);ids=[load_catalog(x)[0].task_id for x in (a,b)]
        r=audit_splits({"train":[a],"evaluation":[b]},embeddings={"model":"fixture","vectors":{ids[0]:[1.,0.],ids[1]:[1.,0.]}})
        self.assertTrue(r["accepted"]);self.assertEqual(r["counts"]["external_embedding_similarity"],1)
    def test_contamination_same_complete_sql_inputs(self):
        a=self.bundle("analytics.duplicate_events",3);b=self.bundle("analytics.ranked_orders",3)
        r=audit_splits({"train":[a],"evaluation":[b]})
        self.assertFalse(r["accepted"]);self.assertEqual(r["counts"]["same_complete_input_artifacts"],1)
    def test_reward_controls_sql_json_python(self):
        ps=[self.bundle(f) for f in ("analytics.duplicate_events",DOCUMENT_FAMILIES[0],AI_FAMILIES[4])]
        r=run_reward_hacking(ps)
        self.assertEqual(r["positive_controls_passed"],3);self.assertEqual(r["negative_false_accepts"],0)
        self.assertGreater(r["rejected_with_partial_credit"],0)
    def test_reward_duplicate_json_and_oversize(self):
        p=self.bundle(AI_FAMILIES[3])
        r=run_reward_hacking([p]);rows={x["control"]:x for x in r["negatives"]}
        self.assertEqual(rows["duplicate_key"]["reason"],"invalid JSON")
        self.assertEqual(rows["oversized_candidate"]["reason"],"candidate byte limit")
    def test_improve_train_only(self):
        p=self.bundle(AI_FAMILIES[4]);q=self.bundle(DOCUMENT_FAMILIES[0]);reg=self.root/"reg"
        publish(reg,"1.0",(p,q),split_map={AI_FAMILIES[4]:"train",DOCUMENT_FAMILIES[0]:"train"})
        r=improve(reg,"1.0","1.1",self.root/"feedback",seed=2026)
        self.assertTrue(r["published"]);self.assertEqual(r["replaced_stronger_cases"],1);self.assertEqual(r["added_unique"],1)
        self.assertGreater(r["additional_private_cases"],0);self.assertTrue(verify_snapshot(reg,"1.1")["accepted"])
        self.assertEqual(registry_status(reg)["active_version"],"1.1")
    def test_improve_refuses_mixed_splits_before_evaluation(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[1]);reg=self.root/"reg"
        publish(reg,"1.0",(a,b),split_map={DOCUMENT_FAMILIES[0]:"train",AI_FAMILIES[1]:"evaluation"})
        with patch("synthforge.improvement.evaluate_bundle") as evaluate:
            with self.assertRaisesRegex(ValueError,"train-split"):improve(reg,"1.0","1.1",self.root/"feedback")
            evaluate.assert_not_called()
    def test_improve_no_publication_on_all_success(self):
        a=self.bundle("analytics.duplicate_events");reg=self.root/"reg"
        publish(reg,"1.0",(a,),split_map={"analytics.duplicate_events":"train"})
        r=improve(reg,"1.0","1.1",self.root/"feedback")
        self.assertFalse(r["published"]);self.assertEqual(registry_status(reg)["active_version"],"1.0")
    def _split_registry(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[1]);c=self.bundle(AI_FAMILIES[3])
        reg=self.root/"split_registry"
        publish(reg,"1.0",(a,b,c),split_map={DOCUMENT_FAMILIES[0]:"train",AI_FAMILIES[1]:"validation",AI_FAMILIES[3]:"evaluation"})
        return reg
    def test_prepared_labels_only_train_validation(self):
        reg=self._split_registry();out=self.root/"prepared"
        manifest=prepare_training(reg,"1.0",out)
        _,rows=load_prepared(out)
        self.assertEqual([m["role"] for m in rows["evaluation"][0]["messages"]],["system","user"])
        self.assertEqual(rows["train"][0]["messages"][-1]["role"],"assistant")
        self.assertEqual(rows["validation"][0]["messages"][-1]["role"],"assistant")
        self.assertTrue(manifest["contamination_audit"]["accepted"])
    def test_prepared_checksum_tamper(self):
        reg=self._split_registry();out=self.root/"prepared";prepare_training(reg,"1.0",out)
        (out/"evaluation_public.jsonl").write_text("{}")
        with self.assertRaisesRegex(ValueError,"checksum"):load_prepared(out)
    def test_prepared_reject_pilot_snapshot(self):
        p=self.bundle(AI_FAMILIES[0]);reg=self.root/"reg";publish(reg,"1.0",(p,))
        with self.assertRaises(ValueError):prepare_training(reg,"1.0",self.root/"prepared")
    def test_prepared_rejects_cross_family_complete_input(self):
        a=self.bundle("analytics.duplicate_events",3);b=self.bundle("analytics.ranked_orders",3);c=self.bundle(AI_FAMILIES[1]);reg=self.root/"reg"
        publish(reg,"1.0",(a,b,c),split_map={"analytics.duplicate_events":"train","analytics.ranked_orders":"evaluation",AI_FAMILIES[1]:"validation"})
        with self.assertRaisesRegex(ValueError,"contamination"):prepare_training(reg,"1.0",self.root/"prepared")
    def test_low_rank_smoke_actual_loss_reduction_and_frozen_base(self):
        r=low_rank_smoke(seed=42);self.assertTrue(r["frozen_base_unchanged"])
        self.assertLess(r["after"]["train_mse"],r["before"]["train_mse"])
        self.assertLess(r["after"]["validation_mse"],r["before"]["validation_mse"])
        self.assertEqual(r,low_rank_smoke(seed=42))
    def test_low_rank_smoke_rank_bounds(self):
        with self.assertRaises(ValueError):low_rank_smoke(rank=10)
    def test_optional_training_preflight_missing_weights(self):
        self.assertFalse(training_preflight(self.root/"missing")["ready"])
    def test_optional_lora_fails_closed_missing_model(self):
        reg=self._split_registry();prepared=self.root/"prepared";prepare_training(reg,"1.0",prepared)
        with self.assertRaisesRegex(ValueError,"unavailable"):lora_train(prepared,self.root/"missing",self.root/"adapter",steps=1)
        self.assertFalse((self.root/"adapter").exists())
    def test_model_identity_weight_change_detected(self):
        p=self.root/"fixture_model";p.mkdir();(p/"config.json").write_text("{}");w=p/"model.safetensors";w.write_bytes(b"hash fixture, not real model")
        a=local_model_identity(p);w.write_bytes(b"changed fixture");self.assertNotEqual(a,local_model_identity(p))
    def test_cli_composition_and_lora_smoke(self):
        a=self.bundle(DOCUMENT_FAMILIES[0]);b=self.bundle(AI_FAMILIES[0])
        code,out,err=self.cli(["compose",str(a),str(b),"--output",str(self.root/"composed")])
        self.assertEqual(code,0,err);self.assertTrue(json.loads(out)["accepted"])
        code,out,err=self.cli(["lora-smoke","--steps","5"])
        self.assertEqual(code,0,err);self.assertTrue(json.loads(out)["frozen_base_unchanged"])

    def test_noop_permutation_rejected(self):
        p=self.bundle(DOCUMENT_FAMILIES[1]);q=self.root/"noop"
        with self.assertRaisesRegex(ValueError,"no change"):
            mutate_bundle(p,MutationStep(operator="permute_inputs",seed=0),q)
        self.assertFalse(q.exists())

    def test_optional_evaluation_missing_model_fails_closed(self):
        from synthforge.training import evaluate_local_lora
        reg=self._split_registry();prepared=self.root/"prepared";prepare_training(reg,"1.0",prepared)
        with self.assertRaisesRegex(ValueError,"unavailable"):
            evaluate_local_lora(prepared,reg,"1.0",self.root/"missing",self.root/"training",self.root/"eval.json")
        self.assertFalse((self.root/"eval.json").exists())
