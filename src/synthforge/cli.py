"""Offline command-line interface for both supported pilot task schema versions."""
from __future__ import annotations

import argparse
import json
import sys
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .compatibility import run_compatibility
from .catalog import ALL_FAMILIES, CATALOG_FAMILIES, generate_family, list_families
from .catalog_validation import is_catalog_bundle, validate_catalog, score_catalog
from .suite import run_suite
from .schema import FAMILY
from .contracts import (
    DatasetManifest, PilotConfiguration, PrivateEvaluatorV2, PublicTaskV2,
    ValidationReceipt, default_pilot_config,
)
from .generator import generate
from .pilot import run_pilot
from .schema import GenerationConfig, PrivateEvaluator, PublicTask
from .scoring import score_sql
from .validation import Check, ValidationReport, load_bundle, validate
from .v2_bundle import (
    bundle_version, generate_v2, load_v2, migrate_v1, model_json, score_v2, validate_v2,
)


def emit(value: dict) -> None:
    print(json.dumps(value, indent=2))


def validate_any(bundle: Path) -> ValidationReport | ValidationReceipt:
    if is_catalog_bundle(bundle):
        return validate_catalog(bundle)
    try:
        version = bundle_version(bundle)
    except (OSError, ValueError, RecursionError):
        return ValidationReport(None, (Check("version_dispatch", False,
            "invalid bundle layout or missing, unsupported, mismatched, or malformed schema version"),))
    return validate_v2(bundle) if version == "0.2" else validate(bundle)


def write_report(path: Path, bundle: Path, report: dict) -> None:
    if path.resolve().is_relative_to(bundle.resolve()):
        raise ValueError("validation report must be outside the task bundle")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")


def read_bounded_json(path:Path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size>20_000_000:
        raise ValueError("JSON report missing, symlinked or too large")
    return json.loads(path.read_text(encoding="utf-8"))

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="synthforge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate a deterministic task bundle (default v0.2)")
    gen.add_argument("--seed", type=int)
    gen.add_argument("--family", choices=ALL_FAMILIES, help="registered task family (default original SQL pilot)")
    gen.add_argument("--month")
    gen.add_argument("--random-orders", type=int)
    gen.add_argument("--schema-version", choices=["0.1", "0.2"])
    gen.add_argument("--config", type=Path, help="strict v0.2 pilot configuration JSON")
    gen.add_argument("--output", type=Path, required=True)
    val = sub.add_parser("validate", help="validate an existing v0.1 or v0.2 pilot bundle")
    val.add_argument("bundle", type=Path)
    val.add_argument("--report", type=Path, help="save a new researcher-only validation report")
    score = sub.add_parser("score", help="validate bundle and score a locally authored SQL file")
    score.add_argument("bundle", type=Path)
    submission = score.add_mutually_exclusive_group(required=True)
    submission.add_argument("--sql-file", type=Path)
    submission.add_argument("--python-file", type=Path)
    submission.add_argument("--json-file", type=Path)
    python_mode = score.add_mutually_exclusive_group()
    python_mode.add_argument("--docker-python", action="store_true", help="run candidate only in the configured Docker worker")
    score.add_argument("--image", default="synthforge-worker:0.12")
    python_mode.add_argument("--trusted-python", action="store_true", help="allow ONLY personally trusted local candidate code; not a sandbox")
    schema = sub.add_parser("schema", help="export a JSON Schema (default v0.2)")
    schema.add_argument("visibility", choices=["public", "private", "receipt", "config", "dataset"])
    schema.add_argument("--schema-version", choices=["0.1", "0.2"], default="0.2")
    pilot = sub.add_parser("pilot", help="run seeded positive/negative controls")
    pilot.add_argument("--output", type=Path, required=True)
    pilot.add_argument("--count", type=int, default=12)
    pilot.add_argument("--schema-version", choices=["0.1", "0.2"], default="0.2")
    migrate = sub.add_parser("migrate", help="validate and copy a v0.1 bundle as v0.2")
    migrate.add_argument("source", type=Path)
    migrate.add_argument("--output", type=Path, required=True)
    compatibility = sub.add_parser("compatibility", help="run migration and score parity experiment")
    compatibility.add_argument("--output", type=Path, required=True)
    compatibility.add_argument("--count", type=int, default=24)
    manifest = sub.add_parser("validate-manifest", help="check dataset manifest split invariants")
    manifest.add_argument("manifest", type=Path)
    sub.add_parser("catalog", help="list all implemented task families and submission kinds")
    suite = sub.add_parser("suite", help="generate, validate, admit or quarantine catalog tasks")
    suite.add_argument("--count-per-family", type=int, default=8)
    suite.add_argument("--seed-start", type=int, default=0)
    suite.add_argument("--family", action="append", choices=CATALOG_FAMILIES)
    suite.add_argument("--output", type=Path, required=True)
    mut = sub.add_parser("mutate", help="materialize and validate a deterministic child")
    mut.add_argument("bundle", type=Path)
    from .mutation import OPERATORS
    mut.add_argument("--operator", required=True, choices=OPERATORS)
    mut.add_argument("--seed", required=True, type=int)
    mut.add_argument("--output", required=True, type=Path)
    reg = sub.add_parser("registry", help="local dataset version registry")
    reg.add_argument("root", type=Path)
    actions = reg.add_subparsers(dest="action", required=True)
    pub = actions.add_parser("publish")
    pub.add_argument("version")
    pub.add_argument("bundles", type=Path, nargs="+")
    pub.add_argument("--split-map", type=Path)
    for name in ("verify","rollback"):
        actions.add_parser(name).add_argument("version")
    diff = actions.add_parser("diff")
    diff.add_argument("before")
    diff.add_argument("after")
    actions.add_parser("status")
    for name in ("docker-check","docker-plan"):
        sub.add_parser(name).add_argument("--image", default="synthforge-worker:0.12")
    baseline = sub.add_parser("baseline", help="evaluate the deterministic public-only baseline")
    baseline.add_argument("dataset", type=Path)
    baseline.add_argument("--per-family", type=int, default=1)
    baseline.add_argument("--output", type=Path)
    provider = sub.add_parser("provider-evaluate", help="opt-in one-task model evaluation")
    provider.add_argument("bundle", type=Path)
    provider.add_argument("--provider", required=True, choices=["openai","anthropic"])
    provider.add_argument("--model", required=True)
    provider.add_argument("--base-url")
    provider.add_argument("--key-env")
    provider.add_argument("--max-tokens", type=int, default=2048)
    provider.add_argument("--token-field", choices=["max_tokens","max_completion_tokens"], default="max_completion_tokens")
    provider.add_argument("--allow-network", action="store_true")
    provider.add_argument("--multi-step",action="store_true")
    provider.add_argument("--max-steps",type=int,default=6)
    provider.add_argument("--max-total-output-tokens",type=int,default=4096)
    provider.add_argument("--image", default="synthforge-worker:0.12")
    trajectory = sub.add_parser("trajectory",help="run a bounded public-only deterministic action policy")
    trajectory.add_argument("bundle",type=Path)
    trajectory.add_argument("--policy",choices=["sql","devops"],default="sql")
    trajectory.add_argument("--max-steps",type=int,default=8)
    trajectory.add_argument("--output",type=Path)
    metrics = sub.add_parser("metrics",help="measure dataset diversity and workflow-completeness proxies")
    metrics.add_argument("dataset",type=Path)
    metrics.add_argument("--per-family",type=int,default=8)
    metrics.add_argument("--pair-cap",type=int,default=5000)
    metrics.add_argument("--seed",type=int,default=42)
    metrics.add_argument("--embeddings",type=Path)
    metrics.add_argument("--reviews",type=Path)
    metrics.add_argument("--output",type=Path)
    for name in ("calibrate","failures"):
        cmd=sub.add_parser(name,help="analyze actual evaluation outcomes")
        cmd.add_argument("report",type=Path)
        cmd.add_argument("--agent")
        cmd.add_argument("--output",type=Path)
        if name=="failures":cmd.add_argument("--reviews",type=Path)
    bench=sub.add_parser("benchmark",help="compare agents on identical validated tasks")
    bench.add_argument("dataset",type=Path)
    bench.add_argument("--registry-version")
    bench.add_argument("--per-family",type=int,default=1)
    bench.add_argument("--config",type=Path)
    bench.add_argument("--store",type=Path,required=True)
    bench.add_argument("--output",type=Path,required=True)
    bench.add_argument("--allow-network",action="store_true")
    track=sub.add_parser("experiments",help="list or inspect tracked SQLite experiments")
    track.add_argument("store",type=Path)
    track.add_argument("action",choices=["list","show"])
    track.add_argument("--id")
    composition=sub.add_parser("compose",help="compose two validated JSON-report parents")
    composition.add_argument("left",type=Path);composition.add_argument("right",type=Path)
    composition.add_argument("--output",type=Path,required=True)
    contamination=sub.add_parser("contamination",help="audit a verified train/validation/evaluation registry snapshot")
    contamination.add_argument("registry",type=Path);contamination.add_argument("version")
    contamination.add_argument("--embeddings",type=Path);contamination.add_argument("--output",type=Path)
    reward=sub.add_parser("reward-test",help="run controlled incorrect candidate probes")
    reward.add_argument("dataset",type=Path);reward.add_argument("--per-family",type=int,default=1)
    reward.add_argument("--output",type=Path)
    improve=sub.add_parser("improve",help="train-only deterministic mutation feedback loop")
    improve.add_argument("registry",type=Path);improve.add_argument("source_version");improve.add_argument("target_version")
    improve.add_argument("--output",type=Path,required=True);improve.add_argument("--seed",type=int,default=42)
    improve.add_argument("--max-candidates",type=int,default=12)
    prep=sub.add_parser("prepare-training",help="validate and export split-safe SFT JSONL")
    prep.add_argument("registry",type=Path);prep.add_argument("version");prep.add_argument("--output",type=Path,required=True)
    prep.add_argument("--allow-review-flags",action="store_true")
    check=sub.add_parser("training-check",help="check optional dependencies and trusted local model weights")
    check.add_argument("--model-dir",type=Path)
    smoke=sub.add_parser("lora-smoke",help="actual CPU low-rank linear adapter optimization (not LLM)")
    smoke.add_argument("--seed",type=int,default=42);smoke.add_argument("--steps",type=int,default=120)
    smoke.add_argument("--rank",type=int,default=2);smoke.add_argument("--output",type=Path)
    train=sub.add_parser("train-lora",help="explicit opt-in local-model PEFT training")
    train.add_argument("prepared",type=Path);train.add_argument("model_dir",type=Path)
    train.add_argument("--output",type=Path,required=True);train.add_argument("--steps",type=int,default=50)
    train.add_argument("--rank",type=int,default=4);train.add_argument("--lr",type=float,default=1e-4)
    train.add_argument("--seed",type=int,default=42);train.add_argument("--max-length",type=int,default=2048)
    train.add_argument("--target-module",action="append");train.add_argument("--device",choices=["cpu","cuda"],default="cpu");train.add_argument("--schedule",choices=["random","easy_to_hard","hard_to_easy"],default="random");train.add_argument("--registry",type=Path);train.add_argument("--version")
    le=sub.add_parser("evaluate-lora",help="optional base/adapted executable held-out comparison")
    le.add_argument("prepared",type=Path);le.add_argument("registry",type=Path);le.add_argument("version");le.add_argument("model_dir",type=Path);le.add_argument("training_output",type=Path)
    le.add_argument("--output",type=Path,required=True);le.add_argument("--max-new-tokens",type=int,default=512);le.add_argument("--max-length",type=int,default=2048);le.add_argument("--device",choices=["cpu","cuda"],default="cpu")
    cur=sub.add_parser("curriculum",help="equal-budget CPU routing curriculum experiment")
    cur.add_argument("prepared",type=Path);cur.add_argument("--epochs",type=int,default=5);cur.add_argument("--output",type=Path,required=True)
    general=sub.add_parser("generalization",help="executable seen/unseen policy stress comparison")
    general.add_argument("registry",type=Path);general.add_argument("version");general.add_argument("--output",type=Path,required=True)
    abl=sub.add_parser("ablation",help="matched disabled-gate experiments")
    abl.add_argument("dataset",type=Path);abl.add_argument("--output",type=Path,required=True)
    ex=sub.add_parser("export",help="public-only task format export")
    ex.add_argument("dataset",type=Path);ex.add_argument("--format",choices=["json","jsonl","csv","parquet","huggingface","instruction"],required=True);ex.add_argument("--output",type=Path,required=True);ex.add_argument("--per-family",type=int,default=1)
    serve=sub.add_parser("serve",help="authenticated local dashboard and REST API")
    serve.add_argument("--workspace",type=Path,required=True);serve.add_argument("--source",type=Path);serve.add_argument("--reports",type=Path);serve.add_argument("--prepared",type=Path);serve.add_argument("--port",type=int,default=8765)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            if args.config:
                if any(x is not None for x in (args.seed, args.month, args.random_orders, args.schema_version, args.family)):
                    raise ValueError("--config cannot be combined with generation flags")
                config = model_json(args.config, PilotConfiguration)
                task = generate_v2(config, args.output)
            else:
                if args.seed is None:
                    raise ValueError("--seed or --config is required")
                if args.family and args.family != FAMILY:
                    if args.schema_version == "0.1" or args.month is not None or args.random_orders is not None:
                        raise ValueError("catalog families require v0.2 and use seed-only generator parameters")
                    task = generate_family(args.family, args.seed, args.output)
                else:
                    generation = GenerationConfig(
                        seed=args.seed, month=args.month if args.month is not None else "2025-01",
                        random_orders=args.random_orders if args.random_orders is not None else 24,
                    )
                    task = (generate(generation, args.output) if args.schema_version == "0.1"
                            else generate_v2(default_pilot_config(generation), args.output))
            emit({"task_id": task.task_id, "schema_version": task.schema_version,
                  "bundle": str(args.output), "public": str(args.output / "public")})
            return 0
        if args.command == "validate":
            report = validate_any(args.bundle)
            if args.report:
                write_report(args.report, args.bundle, report.as_dict())
            emit(report.as_dict())
            return 0 if report.accepted else 1
        if args.command == "score":
            report = validate_any(args.bundle)
            if not report.accepted:
                emit({"passed": False, "reason": "bundle failed validation"})
                return 1
            path = args.sql_file or args.python_file or args.json_file
            kind = "sql" if args.sql_file else "python" if args.python_file else "json"
            if kind == "python" and not (args.trusted_python or args.docker_python):
                raise ValueError("Python scoring requires --trusted-python; never run untrusted agent code")
            if not path.is_file() or path.is_symlink() or path.stat().st_size > 16_384:
                raise ValueError("candidate file missing, symlinked or too large")
            candidate = path.read_text(encoding="utf-8")
            if args.docker_python:
                if kind != "python" or not is_catalog_bundle(args.bundle):
                    raise ValueError("--docker-python requires catalog Python bundle")
                from .docker_runner import score_isolated
                result, status = score_isolated(args.bundle, candidate, image=args.image)
                if result is None:
                    emit({"passed":False,"score":None,"status":status})
                    return 2
                emit({**asdict(result),"status":status})
                return 0 if result.passed else 1
            if is_catalog_bundle(args.bundle):
                result = score_catalog(args.bundle, candidate, kind, trusted_python=args.trusted_python)
            elif kind != "sql":
                raise ValueError("legacy pilot requires SQL file")
            elif isinstance(report, ValidationReceipt):
                task, evaluator = load_v2(args.bundle)
                result = score_v2(args.bundle, candidate, task, evaluator)
            else:
                task, evaluator = load_bundle(args.bundle)
                result = score_sql(args.bundle / "public/database.sqlite", candidate, task, evaluator)
            emit(asdict(result))
            return 0 if result.passed else 1
        if args.command == "schema":
            models = {"public": PublicTaskV2, "private": PrivateEvaluatorV2,
                      "receipt": ValidationReceipt, "config": PilotConfiguration,
                      "dataset": DatasetManifest}
            if args.schema_version == "0.1":
                if args.visibility not in ("public", "private"):
                    raise ValueError("v0.1 has only public/private schemas")
                models = {"public": PublicTask, "private": PrivateEvaluator}
            emit(models[args.visibility].model_json_schema())
            return 0
        if args.command == "pilot":
            report_dict = run_pilot(args.output, args.count, schema_version=args.schema_version)
            emit({k: v for k, v in report_dict.items() if k != "runs"})
            return 0 if report_dict["all_expected"] else 1
        if args.command == "migrate":
            task = migrate_v1(args.source, args.output)
            emit({"task_id": task.task_id, "schema_version": task.schema_version,
                  "bundle": str(args.output)})
            return 0
        if args.command == "compatibility":
            report_dict = run_compatibility(args.output, args.count)
            emit({k: v for k, v in report_dict.items() if k != "runs"})
            return 0 if report_dict["all_expected"] else 1
        if args.command == "catalog":
            emit({"families": list_families(), "count": len(ALL_FAMILIES),"additional_composed_family":"composition.report_pair"})
            return 0
        if args.command == "suite":
            if not 1 <= args.count_per_family <= 100:
                raise ValueError("count per family must be 1–100")
            families = tuple(args.family) if args.family else CATALOG_FAMILIES
            report_dict = run_suite(args.output,families,tuple(range(args.seed_start,args.seed_start+args.count_per_family)))
            emit({k:v for k,v in report_dict.items() if k!="runs"})
            return 0 if report_dict["all_expected"] else 1
        if args.command == "mutate":
            from .mutation import MutationStep, mutate_bundle
            task = mutate_bundle(args.bundle, MutationStep(operator=args.operator, seed=args.seed), args.output)
            emit({"accepted":True,"task_id":task.task_id,"bundle":str(args.output)})
            return 0
        if args.command == "registry":
            from .registry import publish, verify_snapshot, rollback, compare_versions, registry_status
            if args.action == "publish":
                split_map = json.loads(args.split_map.read_text(encoding="utf-8")) if args.split_map else None
                result = publish(args.root,args.version,tuple(args.bundles),split_map=split_map).model_dump(mode="json")
            elif args.action == "verify":
                result = verify_snapshot(args.root,args.version)
            elif args.action == "rollback":
                result = {"active_version":rollback(args.root,args.version)}
            elif args.action == "diff":
                result = compare_versions(args.root,args.before,args.after)
            else:
                result = registry_status(args.root)
            emit(result)
            return 0
        if args.command in ("docker-check","docker-plan"):
            from .docker_runner import preflight, docker_plan
            result = preflight(args.image) if args.command == "docker-check" else {"command":docker_plan(args.image)}
            emit(result)
            return 0 if result.get("available",True) else 2
        if args.command == "baseline":
            from .agents import BaselineAgent, run_evaluation, select_bundles
            result = run_evaluation(select_bundles(args.dataset,args.per_family),BaselineAgent())
            if args.output:
                write_report(args.output,args.dataset,result)
            emit(result if not args.output else {k:v for k,v in result.items() if k!="runs"})
            return 0
        if args.command == "provider-evaluate":
            from .agents import evaluate_bundle
            from .providers import ProviderAgent, ProviderActionAgent, ProviderConfig
            if not args.allow_network:
                raise ValueError("provider evaluation requires explicit --allow-network")
            base = args.base_url or ("https://api.openai.com/v1" if args.provider=="openai" else "https://api.anthropic.com/v1")
            config = ProviderConfig(args.provider,args.model,base,args.key_env or
                    ("OPENAI_API_KEY" if args.provider=="openai" else "ANTHROPIC_API_KEY"),
                    max_tokens=args.max_tokens,token_field=args.token_field)
            agent=ProviderActionAgent(config,allow_network=True,max_steps=args.max_steps,max_total_output_tokens=args.max_total_output_tokens,image=args.image) if args.multi_step else ProviderAgent(config,allow_network=True)
            result = evaluate_bundle(args.bundle,agent,image=args.image)
            emit(result)
            return 0 if result["score"] and result["score"]["passed"] else 1
        if args.command == "trajectory":
            from .agents import evaluate_bundle
            from .trajectory import StepAgent,PreviewSQLPolicy,LoopBudget
            from .devops_policy import DevOpsPolicy
            result=evaluate_bundle(args.bundle,StepAgent(PreviewSQLPolicy() if args.policy=="sql" else DevOpsPolicy(),budget=LoopBudget(max_steps=args.max_steps)))
            if args.output:write_report(args.output,args.bundle,result)
            emit(result)
            return 0
        if args.command == "metrics":
            from .quality_metrics import measure
            from .agents import select_bundles
            result=measure(select_bundles(args.dataset,args.per_family),seed=args.seed,pair_cap=args.pair_cap,
                           embeddings=read_bounded_json(args.embeddings) if args.embeddings else None,
                           reviews=read_bounded_json(args.reviews) if args.reviews else None)
            if args.output:write_report(args.output,args.dataset,result)
            emit(result)
            return 0
        if args.command in ("calibrate","failures"):
            from .calibration import calibrate
            from .failures import failure_report
            data=read_bounded_json(args.report)
            rows=data.get("outcomes",data.get("runs"))
            if not isinstance(rows,list):raise ValueError("evaluation report must contain outcomes or runs")
            if args.agent:rows=[r for r in rows if r["agent"]==args.agent]
            if not rows:raise ValueError("no selected evaluation records")
            result=calibrate(rows) if args.command=="calibrate" else failure_report(rows,read_bounded_json(args.reviews) if args.reviews else None)
            if args.output:write_report(args.output,args.report,result)
            emit(result)
            return 0
        if args.command == "benchmark":
            from .benchmark import controls_spec,BenchmarkSpec,run_benchmark
            from .agents import select_bundles
            from .experiments import ExperimentStore
            if args.output.exists() or args.output.resolve().is_relative_to(args.dataset.resolve()) or args.store.resolve().is_relative_to(args.dataset.resolve()) or args.store.resolve()==args.output.resolve():
                raise ValueError("benchmark needs fresh report and experiment store outside dataset")
            spec=BenchmarkSpec.model_validate_json(args.config.read_text(encoding="utf-8")) if args.config else controls_spec()
            verified=None
            if args.registry_version:
                from .registry import read_snapshot,verify_snapshot
                verified=verify_snapshot(args.dataset,args.registry_version)
                snap=read_snapshot(args.dataset,args.registry_version)
                if any(e.split!="pilot" and e.split!="evaluation" for e in snap.entries):
                    raise ValueError("benchmark registry snapshot must contain only pilot/evaluation entries")
                selected=[args.dataset/"objects"/e.object_id/"bundle" for e in snap.entries]
            else:
                selected=select_bundles(args.dataset,args.per_family)
            result=run_benchmark(selected,spec,ExperimentStore(args.store),allow_network=args.allow_network,source_snapshot=verified)
            write_report(args.output,args.dataset,result)
            emit({k:v for k,v in result.items() if k not in ("outcomes","failure_analysis","calibration")})
            return 0
        if args.command == "experiments":
            from .experiments import ExperimentStore
            if not args.store.is_file():raise ValueError("experiment store missing")
            store=ExperimentStore(args.store)
            if args.action=="show" and not args.id:raise ValueError("show requires --id")
            emit({"experiments":store.list()} if args.action=="list" else store.report(args.id))
            return 0
        if args.command=="compose":
            from .mutation import compose_bundles
            t=compose_bundles(args.left,args.right,args.output)
            emit({"accepted":True,"task_id":t.task_id,"family":t.family,"output":str(args.output)})
            return 0
        if args.command=="contamination":
            from .contamination import registry_splits,audit_splits
            result=audit_splits(registry_splits(args.registry,args.version),embeddings=read_bounded_json(args.embeddings) if args.embeddings else None)
            if args.output:write_report(args.output,args.registry,result)
            emit(result);return 0 if result["accepted"] else 1
        if args.command=="reward-test":
            from .adversarial import run_reward_hacking
            from .agents import select_bundles
            result=run_reward_hacking(select_bundles(args.dataset,args.per_family))
            if args.output:write_report(args.output,args.dataset,result)
            emit({k:v for k,v in result.items() if k not in ("positives","negatives")})
            return 0 if result["negative_false_accepts"]==0 and result["positive_controls_passed"]==result["tasks"] else 1
        if args.command=="improve":
            from .improvement import improve
            result=improve(args.registry,args.source_version,args.target_version,args.output,seed=args.seed,max_candidates=args.max_candidates)
            emit({k:v for k,v in result.items() if k not in ("before_outcomes","after_outcomes")})
            return 0 if result["published"] else 1
        if args.command=="prepare-training":
            from .training import prepare_training
            result=prepare_training(args.registry,args.version,args.output,allow_review_flags=args.allow_review_flags)
            emit({k:v for k,v in result.items() if k!="contamination_audit"})
            return 0
        if args.command=="training-check":
            from .training import training_preflight
            result=training_preflight(args.model_dir);emit(result)
            return 0 if result["ready"] else 2
        if args.command=="lora-smoke":
            from .training import low_rank_smoke
            result=low_rank_smoke(seed=args.seed,steps=args.steps,rank=args.rank)
            if args.output:write_report(args.output,Path("__no_bundle__"),result)
            emit({k:v for k,v in result.items() if k not in ("history","adapter")})
            return 0
        if args.command=="train-lora":
            from .training import lora_train
            result=lora_train(args.prepared,args.model_dir,args.output,rank=args.rank,steps=args.steps,lr=args.lr,
                              seed=args.seed,max_length=args.max_length,target_modules=tuple(args.target_module or ("q_proj","v_proj")),device=args.device,schedule=args.schedule,registry=args.registry,version=args.version)
            emit({k:v for k,v in result.items() if k!="training_history"});return 0
        if args.command=="evaluate-lora":
            from .training import evaluate_local_lora
            result=evaluate_local_lora(args.prepared,args.registry,args.version,args.model_dir,args.training_output,args.output,max_new_tokens=args.max_new_tokens,max_length=args.max_length,device=args.device)
            emit({k:v for k,v in result.items() if k not in ("base","adapted")});return 0
        if args.command=="curriculum":
            from .curriculum import curriculum_experiment
            result=curriculum_experiment(args.prepared,epochs=args.epochs);write_report(args.output,args.prepared,result);emit(result["summary"]);return 0
        if args.command=="generalization":
            from .generalization import generalization_experiment
            result=generalization_experiment(args.registry,args.version,args.output)
            write_report(args.output/"report.json",args.registry,result);emit(result["groups"]);return 0
        if args.command=="ablation":
            from .ablation import ablation_experiment
            from .agents import select_bundles
            result=ablation_experiment(select_bundles(args.dataset),args.output)
            write_report(args.output/"report.json",args.dataset,result);emit({k:v for k,v in result.items() if k!="rows"});return 0
        if args.command=="export":
            from .exports import export_dataset
            from .agents import select_bundles
            emit(export_dataset(select_bundles(args.dataset,args.per_family),args.output,args.format));return 0
        if args.command=="serve":
            import os
            try:
                import uvicorn
                from .api import create_app
            except ImportError:raise ValueError("install optional web dependencies: pip install -e .[web]") from None
            token=os.environ.get("SYNTHFORGE_API_TOKEN","")
            if not 1024<=args.port<=65535:raise ValueError("port 1024–65535")
            if args.source is not None and (args.workspace.resolve().is_relative_to(args.source.resolve()) or args.source.resolve().is_relative_to(args.workspace.resolve())):raise ValueError("source and writable workspace must be separate")
            uvicorn.run(create_app(args.workspace,token=token,source=args.source,reports=args.reports,prepared=args.prepared),host="127.0.0.1",port=args.port,access_log=False)
            return 0
        if args.command == "validate-manifest":
            dataset = model_json(args.manifest, DatasetManifest)
            emit({"accepted": True, "dataset_id": dataset.dataset_id,
                  "dataset_version": dataset.dataset_version, "entries": len(dataset.entries),
                  "scope": "manifest structure and within-manifest family splits only"})
            return 0
    except (OSError, ValueError, TypeError, RecursionError, KeyError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2
