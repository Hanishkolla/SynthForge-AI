"""Public-artifact-only agent interface and honest deterministic baseline evaluation."""
from __future__ import annotations
import hashlib
import json
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from .contracts import PublicTaskV2
from .catalog_validation import load_catalog, validate_catalog, score_catalog
from .docker_runner import DEFAULT_IMAGE, score_isolated

@dataclass(frozen=True)
class Proposal:
    kind: str
    candidate: str = ""
    reason: str = ""
    model: str | None = None
    usage: dict | None = None

class PublicWorkspace:
    """Capability-style data access, not a security sandbox for arbitrary agent plugins."""
    def __init__(self, public_root: Path, task: PublicTaskV2, *, max_reads=12, max_bytes=48_000):
        self.task = task
        self._root = public_root
        self._artifacts = {a.path: a for a in task.artifacts}
        self._max_reads = max_reads
        self._max_bytes = max_bytes
        self.trace = []
        self._bytes = 0
        self._reads = 0

    def read_text(self, name: str) -> str:
        if self._reads >= self._max_reads:
            raise ValueError("public read count limit")
        a = self._artifacts.get(name)
        if a is None or not (a.media_type.startswith("text/") or a.media_type == "application/json"):
            raise ValueError("undeclared or non-text artifact")
        if a.size_bytes + self._bytes > self._max_bytes:
            raise ValueError("public read byte limit")
        p = self._root / name
        if p.is_symlink() or not p.is_file():
            raise ValueError("invalid public artifact")
        raw = p.read_bytes()
        if len(raw) != a.size_bytes or hashlib.sha256(raw).hexdigest() != a.sha256:
            raise ValueError("public integrity failure")
        self._bytes += len(raw)
        self._reads += 1
        self.trace.append({"action": "read", "path": name, "bytes": len(raw)})
        return raw.decode("utf-8")

class BaselineAgent:
    """Small hand-authored rules; a weak, reproducible control, not a trained agent."""
    label = "deterministic_public_rules_v1"
    def propose(self, workspace: PublicWorkspace) -> Proposal:
        task = workspace.task
        if task.expected_output.kind == "sql_rows":
            workspace.read_text("schema.json")
            if task.family == "analytics.duplicate_events":
                return Proposal("sql", "SELECT event_key,event_type,count(1) duplicate_count FROM events GROUP BY 1,2 HAVING count(1)>1 ORDER BY 1,2")
            if task.family == "analytics.running_revenue":
                return Proposal("sql", "SELECT order_date,sum(amount_cents) daily_cents,sum(sum(amount_cents)) OVER (ORDER BY order_date) running_cents FROM orders WHERE status='paid' GROUP BY order_date ORDER BY order_date")
            return Proposal("abstain", reason="no baseline SQL rule")
        if task.expected_output.kind == "file_state":
            return Proposal("python", workspace.read_text("solution.py"), "unchanged public starter control")
        if task.expected_output.kind == "structured_json" and task.family == "data.reconciliation_report":
            data = json.loads(workspace.read_text("input.json"))
            sums = [{}, {}]
            for i, side in enumerate(("left", "right")):
                for row in data[side]:
                    account = row["account"]
                    sums[i][account] = sums[i].get(account, 0) + row["amount_cents"]
            items = []
            for account in sorted(sums[0].keys() | sums[1].keys()):
                left, right = (d.get(account, 0) for d in sums)
                if left != right:
                    items.append(dict(account=account, left_cents=left, right_cents=right, difference_cents=left-right))
            return Proposal("json", json.dumps({"mismatches": items}))
        return Proposal("abstain", reason="unsupported output")

def evaluate_bundle(bundle: Path, agent, *, image: str = DEFAULT_IMAGE) -> dict:
    start = time.monotonic()
    if not validate_catalog(bundle).accepted:
        raise ValueError("agent evaluation requires a canonically accepted catalog bundle")
    task, _ = load_catalog(bundle)
    validation_ms = round((time.monotonic()-start)*1000, 2)
    agent_start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="sf-public-") as d:
        root = Path(d)
        for artifact in task.artifacts:
            dest = root / artifact.path
            dest.parent.mkdir(parents=True, exist_ok=True)
            raw = (bundle / "public" / artifact.path).read_bytes()
            if hashlib.sha256(raw).hexdigest() != artifact.sha256 or len(raw) != artifact.size_bytes:
                raise ValueError("public artifact changed")
            dest.write_bytes(raw)
        workspace = PublicWorkspace(root, task)
        try:
            proposal = agent.propose(workspace)
            if not isinstance(proposal, Proposal):
                raise ValueError("invalid agent proposal")
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            proposal = Proposal("abstain", reason="agent proposal failed")
        trace = list(workspace.trace)
    agent_ms = round((time.monotonic()-agent_start)*1000, 2)
    score_start = time.monotonic()
    expected = {"sql_rows":"sql", "file_state":"python", "structured_json":"json"}.get(task.expected_output.kind)
    result = None
    status = "abstained"
    if proposal.kind != "abstain":
        if proposal.kind != expected or not proposal.candidate.strip() or len(proposal.candidate.encode()) > task.resource_budget.max_input_bytes:
            status = "invalid_proposal"
        elif proposal.kind == "python":
            # Only the exact canonical starter from the built-in control is trusted.
            if type(agent) is BaselineAgent and proposal.candidate == (bundle/"public/solution.py").read_text(encoding="utf-8"):
                result = score_catalog(bundle, proposal.candidate, "python", trusted_python=True)
                status = "scored_trusted_starter_control"
            else:
                result, status = score_isolated(bundle, proposal.candidate, image=image)
        else:
            result = score_catalog(bundle, proposal.candidate, proposal.kind)
            status = "scored"
    score_ms = round((time.monotonic()-score_start)*1000, 2)
    trace = [dict(event, sequence=i+1) for i,event in enumerate(trace)]
    trace.append({"sequence":len(trace)+1,"action":"proposal","kind":proposal.kind,
                  "candidate_sha256":hashlib.sha256(proposal.candidate.encode()).hexdigest() if proposal.candidate else None})
    trace.append({"sequence":len(trace)+1,"action":"grade","status":status})
    return {"task_id": task.task_id, "family": task.family, "domain":task.domain,
            "declared_difficulty":task.difficulty.level,"agent": agent.label,
            "status": status, "proposal_kind": proposal.kind,
            "proposal_sha256": hashlib.sha256(proposal.candidate.encode()).hexdigest() if proposal.candidate else None,
            "model": proposal.model, "usage": proposal.usage, "cost": None,
            "reason": proposal.reason if type(agent) is BaselineAgent or agent.label.startswith("provider_") or proposal.reason in ("agent_deadline","policy_error","step_budget_exhausted","policy_abstained") else "",
            "score": asdict(result) if result else None,
            "trace": trace, "elapsed_ms": round((time.monotonic()-start)*1000, 2),
            "validation_ms":validation_ms,"agent_ms":agent_ms,"score_ms":score_ms,
            "tool_calls":sum(e["action"] in ("read","edit","sql_preview","test_public") for e in trace),
            "invalid_actions":sum(e.get("status")=="rejected" for e in trace)}

def select_bundles(dataset: Path, per_family: int = 1) -> list[Path]:
    if not 1 <= per_family <= 100:
        raise ValueError("per-family count must be 1–100")
    counts = {}
    selected = []
    for path in sorted(dataset.iterdir()):
        if not path.is_dir():
            continue
        task, _ = load_catalog(path)
        n = counts.get(task.family, 0)
        if n < per_family:
            selected.append(path)
            counts[task.family] = n+1
    if not selected:
        raise ValueError("no catalog bundles")
    return selected

def run_evaluation(bundles: list[Path], agent, *, image: str = DEFAULT_IMAGE) -> dict:
    results = [evaluate_bundle(b, agent, image=image) for b in bundles]
    scored = [r["score"] for r in results if r["score"] is not None]
    return {"agent": agent.label, "attempted": len(results), "scored": len(scored),
            "passed": sum(s["passed"] for s in scored),
            "abstained": sum(r["status"] == "abstained" for r in results),
            "unscored_other": len(results)-len(scored)-sum(r["status"] == "abstained" for r in results),
            "mean_score_scored_only": sum(s["score"] for s in scored)/len(scored) if scored else None,
            "pass_fraction_all_attempted": sum(s["passed"] for s in scored)/len(results) if results else None,
            "runs": results}
