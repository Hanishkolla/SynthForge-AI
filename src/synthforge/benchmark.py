"""Paired, versioned evaluation of deterministic controls or explicitly opted-in providers."""
from __future__ import annotations
from collections import defaultdict
from pathlib import Path
import random
from typing import Literal
from pydantic import Field, model_validator
from .schema import Contract
from .agents import BaselineAgent,evaluate_bundle
from .catalog_validation import load_catalog
from .trajectory import StepAgent,PreviewSQLPolicy,LoopBudget
from .providers import ProviderAgent,ProviderActionAgent,ProviderConfig
from .experiments import ExperimentStore,dataset_identity
from .calibration import eligible,calibrate
from .failures import failure_report

class AgentSpec(Contract):
    name: str = Field(min_length=1,max_length=80)
    kind: Literal["baseline","sql_preview","devops_rules","provider","provider_actions"]
    provider: Literal["openai","anthropic"]|None = None
    model: str|None = None
    base_url: str|None = None
    key_env: str|None = None
    max_tokens: int = Field(default=2048,ge=1,le=8192)
    token_field: Literal["max_tokens","max_completion_tokens"]="max_completion_tokens"
    max_steps: int = Field(default=6,ge=1,le=12)
    max_total_output_tokens: int = Field(default=4096,ge=1,le=16384)
    input_usd_per_million: float|None = Field(default=None,ge=0,le=10_000)
    output_usd_per_million: float|None = Field(default=None,ge=0,le=10_000)
    pricing_source: str|None=None
    @model_validator(mode="after")
    def check(self):
        if self.kind in ("provider","provider_actions"):
            if not all((self.provider,self.model,self.base_url,self.key_env)) or not self.name.startswith("provider_"):
                raise ValueError("provider requires unique provider_ name, endpoint, model and key environment")
            ProviderConfig(self.provider,self.model,self.base_url,self.key_env,max_tokens=self.max_tokens,token_field=self.token_field)
        elif any(v is not None for v in (self.provider,self.model,self.base_url,self.key_env,self.input_usd_per_million,self.output_usd_per_million,self.pricing_source)):
            raise ValueError("local control must not specify provider configuration or pricing")
        rates=(self.input_usd_per_million,self.output_usd_per_million)
        if any(v is not None for v in rates) and (any(v is None for v in rates) or not self.pricing_source):
            raise ValueError("cost estimate needs both rates and provenance")
        return self

class BenchmarkSpec(Contract):
    name: str = Field(min_length=1,max_length=100)
    seed: int = Field(ge=0,le=2**32-1)
    agents: tuple[AgentSpec,...] = Field(min_length=1,max_length=8)
    bootstrap_replicates: int = Field(default=1000,ge=100,le=5000)
    docker_image: str = "synthforge-worker:0.12"
    @model_validator(mode="after")
    def check(self):
        if len({a.name for a in self.agents})!=len(self.agents):raise ValueError("duplicate agent names")
        return self

def controls_spec():
    return BenchmarkSpec(name="offline_policy_comparison",seed=42,agents=(
        AgentSpec(name="deterministic_public_rules_v1",kind="baseline"),
        AgentSpec(name="deterministic_sql_preview_v1",kind="sql_preview"),
        AgentSpec(name="deterministic_devops_rules_v1",kind="devops_rules")))

def make_agent(spec,*,allow_network,image):
    if spec.kind=="baseline":
        agent=BaselineAgent()
    elif spec.kind=="sql_preview":
        agent=StepAgent(PreviewSQLPolicy(),image=image)
    elif spec.kind=="devops_rules":
        from .devops_policy import DevOpsPolicy
        agent=StepAgent(DevOpsPolicy(),image=image)
    else:
        if not allow_network:raise ValueError("live provider benchmark requires explicit --allow-network")
        config=ProviderConfig(spec.provider,spec.model,spec.base_url,spec.key_env,max_tokens=spec.max_tokens,token_field=spec.token_field)
        agent=(ProviderActionAgent(config,allow_network=True,max_steps=spec.max_steps,max_total_output_tokens=spec.max_total_output_tokens,image=image)
               if spec.kind=="provider_actions" else ProviderAgent(config,allow_network=True))
    agent.label=spec.name
    return agent

def estimate_cost(row,spec):
    usage=row.get("usage")
    if (spec.input_usd_per_million is None or spec.output_usd_per_million is None or not usage or
        "input_tokens" not in usage or "output_tokens" not in usage):return None
    return {"estimated_usd":(usage["input_tokens"]*spec.input_usd_per_million+usage["output_tokens"]*spec.output_usd_per_million)/1e6,
            "pricing_source":spec.pricing_source,"scope":"usage times user-supplied input/output rates; not actual invoice"}

def _summary(rows):
    scores=[r["score"] for r in rows if r["score"] is not None]
    complete=[r for r in rows if eligible(r) is not None]
    full=sum(s["passed"] for s in scores)
    usage=[r["usage"] for r in rows if r.get("usage")]
    costs=[r["cost"]["estimated_usd"] for r in rows if r.get("cost")]
    return {"attempted":len(rows),"scored":len(scores),"fully_correct":full,
            "pass_fraction_all_attempted":full/len(rows) if rows else None,
            "eligible":len(complete),"pass_fraction_eligible":full/len(complete) if complete else None,
            "mean_score_scored_only":sum(s["score"] for s in scores)/len(scores) if scores else None,
            "abstained":sum(r["status"]=="abstained" for r in rows),
            "other_unscored":len(rows)-len(scores)-sum(r["status"]=="abstained" for r in rows),
            "mean_agent_ms":sum(r["agent_ms"] for r in rows)/len(rows) if rows else None,
            "total_tool_calls":sum(r["tool_calls"] for r in rows),
            "total_invalid_actions":sum(r["invalid_actions"] for r in rows),
            "provider_request_attempts":sum(e.get("action")=="provider_request" for r in rows for e in r["trace"]),
            "usage_records":len(usage),"input_token_records":sum("input_tokens" in u for u in usage),
            "output_token_records":sum("output_tokens" in u for u in usage),
            "observed_input_tokens":sum(u["input_tokens"] for u in usage if "input_tokens" in u) if any("input_tokens" in u for u in usage) else None,
            "observed_output_tokens":sum(u["output_tokens"] for u in usage if "output_tokens" in u) if any("output_tokens" in u for u in usage) else None,
            "estimated_cost_records":len(costs),"estimated_cost_usd_partial":sum(costs) if costs else None,
            "reported_models":sorted({r["model"] for r in rows if r.get("model")})}

def paired_compare(left,right,*,seed=42,reps=1000):
    a={r["task_id"]:r for r in left};b={r["task_id"]:r for r in right}
    if len(a)!=len(left) or len(b)!=len(right) or set(a)!=set(b):raise ValueError("paired benchmark needs identical task IDs")
    groups=defaultdict(list);wins=losses=ties=0
    for ident in sorted(a):
        if a[ident]["family"]!=b[ident]["family"]:raise ValueError("paired family mismatch")
        x,y=eligible(a[ident]),eligible(b[ident])
        if x is None or y is None:continue
        diff=y-x;groups[a[ident]["family"]].append(diff)
        wins+=diff>0;losses+=diff<0;ties+=diff==0
    means=[sum(v)/len(v) for _,v in sorted(groups.items())]
    rng=random.Random(seed);interval=None
    if len(means)>=2:
        draws=sorted(sum(rng.choice(means) for _ in means)/len(means) for _ in range(reps))
        interval=[draws[int(.025*(reps-1))],draws[int(.975*(reps-1))]]
    return {"shared_tasks":len(a),"paired_eligible":wins+losses+ties,"omitted_unscored_pairs":len(a)-wins-losses-ties,
            "right_only_pass":wins,"left_only_pass":losses,"same_full_pass_status":ties,
            "family_weighted_pass_difference_right_minus_left":sum(means)/len(means) if means else None,
            "family_cluster_bootstrap_95_exploratory":interval,"families":len(means),"replicates":reps,
            "scope":"descriptive paired comparison; family-level resampling, not general-model significance"}

def benchmark_report(records,spec):
    from itertools import combinations
    grouped={a.name:[r for r in records if r["agent"]==a.name] for a in spec.agents}
    return {"comparison_kind":"provider_and_or_control" if any(a.kind in ("provider","provider_actions") for a in spec.agents) else "deterministic_controls_only",
            "agents":[{"name":a.name,"kind":a.kind,**_summary(grouped[a.name])} for a in spec.agents],
            "paired":[{"left":a.name,"right":b.name,**paired_compare(grouped[a.name],grouped[b.name],seed=spec.seed,reps=spec.bootstrap_replicates)}
                      for a,b in combinations(spec.agents,2)],
            "calibration":[calibrate(grouped[a.name]) for a in spec.agents if grouped[a.name]],
            "failure_analysis":failure_report(records),
            "scope":"same validated inputs; deterministic starter uses explicit trusted host control; model Python requires Docker; no LLM performance claimed for offline controls"}

def run_benchmark(bundles:list[Path],spec:BenchmarkSpec,store:ExperimentStore,*,allow_network=False,source_snapshot=None):
    agents=[make_agent(a,allow_network=allow_network,image=spec.docker_image) for a in spec.agents]
    identity=dataset_identity(bundles)
    configuration=spec.model_dump(mode="json")
    configuration["verified_source_snapshot"]=source_snapshot
    ident=store.create(configuration,identity,[a.name for a in spec.agents])
    # Fixed seed determines order; all agents see identical tasks, each with a fresh public workspace.
    records=[]
    try:
        ordered=sorted(bundles,key=lambda p:load_catalog(p)[0].task_id)
        random.Random(spec.seed).shuffle(ordered)
        identity_by_id={e["task_id"]:e for e in identity["entries"]}
        from .contracts import digest_model
        for b in ordered:
            task,private=load_catalog(b);entry=identity_by_id[task.task_id]
            if digest_model(task)!=entry["public_sha256"] or digest_model(private)!=entry["private_sha256"]:
                raise ValueError("dataset changed during benchmark")
            for agent,a in zip(agents,spec.agents):
                r=evaluate_bundle(b,agent,image=spec.docker_image)
                r["cost"]=estimate_cost(r,a)
                store.record(ident,r);records.append(r)
        store.finish(ident)
    except (Exception,KeyboardInterrupt):
        store.finish(ident,success=False)
        raise
    return {"experiment_id":ident,"dataset_sha256":identity["sha256"],"verified_source_snapshot":source_snapshot,**benchmark_report(records,spec),"outcomes":records}
