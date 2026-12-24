"""Reproduce M13–19 offline research; no paid provider calls or live infrastructure."""
import argparse,json
from pathlib import Path
from synthforge.devops_families import DEVOPS_FAMILIES
from synthforge.suite import run_suite
from synthforge.agents import select_bundles
from synthforge.quality_metrics import measure,mutation_pair_diagnostics
from synthforge.registry import publish,verify_snapshot
from synthforge.benchmark import controls_spec,run_benchmark
from synthforge.experiments import ExperimentStore

def save(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+"\n",encoding="utf-8")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("original_catalog",type=Path)
    p.add_argument("mutations",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    print("Generating/validating 40 DevOps instances",flush=True)
    dev=run_suite(args.output/"devops",DEVOPS_FAMILIES,tuple(range(8)))
    if not dev["all_expected"]:raise RuntimeError("DevOps validation failure")
    selected=select_bundles(args.original_catalog,4)+select_bundles(args.output/"devops/accepted",4)
    print("Publishing and verifying 84-entry balanced snapshot",flush=True)
    registry=args.output/"registry"
    snap=publish(registry,"0.19.0",tuple(selected))
    verified=verify_snapshot(registry,"0.19.0")
    bundles=[registry/"objects"/e.object_id/"bundle" for e in snap.entries]
    print("Measuring lexical and structural diversity and realism proxies",flush=True)
    metrics=measure(bundles)
    baseline_roots=select_bundles(args.original_catalog,1)
    variants=sorted(p for p in args.mutations.iterdir() if p.is_dir())
    mutation_comparison={"roots":measure(baseline_roots),"roots_plus_variants":measure(baseline_roots+variants),
        "matched":mutation_pair_diagnostics(baseline_roots,variants),
        "scope":"derivative convenience sample; separate corpus TF-IDF summaries not directly comparable; matched diagnostic uses shared space"}
    save(args.output/"quality-metrics.json",metrics)
    save(args.output/"mutation-metrics.json",mutation_comparison)
    print("Running three deterministic control policies under identical snapshot membership",flush=True)
    spec=controls_spec();store=ExperimentStore(args.output/"experiments.sqlite")
    benchmark=run_benchmark(bundles,spec,store,source_snapshot=verified)
    tracked=store.report(benchmark["experiment_id"])
    assert tracked["status"]=="completed" and len(tracked["outcomes"])==len(benchmark["outcomes"])
    save(args.output/"benchmark.json",benchmark)
    save(args.output/"tracked-experiment.json",tracked)
    summary={"devops":{k:v for k,v in dev.items() if k!="runs"},
             "registry":verified,"metrics":{k:v for k,v in metrics.items() if k!="dataset_public_sha256s"},
             "mutation_metrics":{k:{x:v for x,v in val.items() if x in ("accepted_bundles","exact_duplicate_excess","logical_duplicate_excess","lexical_similarity","family_entropy","structural_signatures")} for k,val in mutation_comparison.items() if isinstance(val,dict) and k!="matched"},
             "matched_mutation_diagnostics":mutation_comparison["matched"],
             "benchmark":{"experiment_id":benchmark["experiment_id"],"dataset_sha256":benchmark["dataset_sha256"],
                          "comparison_kind":benchmark["comparison_kind"],"agents":benchmark["agents"],
                          "paired":benchmark["paired"],"outcomes":len(benchmark["outcomes"]),
                          "failure_categories":benchmark["failure_analysis"]["categories"],"calibration":benchmark["calibration"]},
             "live_model_api_calls":0,"expert_reviews":0,"live_devops_cluster_runs":0}
    save(args.output/"summary.json",summary)
    print(json.dumps(summary,indent=2,allow_nan=False))
if __name__=="__main__":main()
