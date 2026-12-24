"""Bounded public-only action loop for trusted in-process agent adapters.

The loop is a capability interface, not a hard timeout or sandbox for adapter
code. Candidate Python is never executed here on the host.
"""
from __future__ import annotations
import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any
from .agents import Proposal, PublicWorkspace
from .docker_runner import DEFAULT_IMAGE, execute
from .general_scoring import strict_json_equal
from .scoring import QueryRejected, run_query

@dataclass(frozen=True)
class Action:
    kind: str
    argument: str = ""
    submission: str = ""

@dataclass(frozen=True)
class LoopBudget:
    max_steps: int = 8
    max_reads: int = 6
    max_previews: int = 1
    max_edits: int = 2
    wall_ms: int = 10_000
    def __post_init__(self):
        for value, low, high in ((self.max_steps,1,40),(self.max_reads,0,12),
                                 (self.max_previews,0,5),(self.max_edits,0,5),
                                 (self.wall_ms,100,120_000)):
            if type(value) is not int or not low <= value <= high:
                raise ValueError("invalid action-loop budget")

def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

class StepAgent:
    """Adapter for a step(task, observations) policy; observations are public."""
    def __init__(self, policy, *, budget: LoopBudget = LoopBudget(), image=DEFAULT_IMAGE):
        self.policy = policy
        self.budget = budget
        self.image = image
        self.label = policy.label

    def propose(self, workspace: PublicWorkspace) -> Proposal:
        task = workspace.task
        observations = []
        counts = {"read":0,"preview":0,"edit":0}
        draft = ""
        deadline = time.monotonic() + self.budget.wall_ms / 1000
        max_size = task.resource_budget.max_input_bytes
        def add(kind, status, **details):
            workspace.trace.append({"action":kind,"status":status,**details})
        def stopped(reason):
            add("stop","blocked",reason=reason)
            return Proposal("abstain",reason=reason)
        for index in range(self.budget.max_steps):
            if time.monotonic() >= deadline:
                return stopped("agent_deadline")
            try:
                action = self.policy.step(task, tuple(observations))
            except (TypeError, ValueError, KeyError, IndexError, OSError, RecursionError):
                return stopped("policy_error")
            if time.monotonic() >= deadline:
                return stopped("agent_deadline")
            if (not isinstance(action,Action) or not isinstance(action.argument,str)
                or not isinstance(action.submission,str) or len(action.argument.encode()) > max_size
                or action.kind not in ("read","sql_preview","edit","test_public","submit","abstain")):
                add("invalid_action","rejected")
                observations.append({"status":"rejected","message":"invalid action"})
                continue
            try:
                if action.kind == "read":
                    if counts["read"] >= self.budget.max_reads:
                        raise ValueError("read limit")
                    counts["read"] += 1
                    # Workspace also enforces declared paths, integrity and byte budget.
                    value = workspace.read_text(action.argument)
                    observations.append({"status":"ok","action":"read","path":action.argument,"content":value})
                elif action.kind == "edit":
                    if task.expected_output.kind != "file_state" or counts["edit"] >= self.budget.max_edits:
                        raise ValueError("edit not allowed")
                    counts["edit"] += 1
                    draft = action.argument
                    add("edit","ok",candidate_sha256=sha(draft),bytes=len(draft.encode()))
                    observations.append({"status":"ok","action":"edit"})
                elif action.kind in ("sql_preview","test_public"):
                    # The task's tool budget applies to execution previews; final grade is separate.
                    if counts["preview"] >= min(self.budget.max_previews,task.resource_budget.max_tool_calls):
                        raise ValueError("execution preview limit")
                    counts["preview"] += 1
                    if action.kind == "sql_preview" and task.expected_output.kind == "sql_rows":
                        if counts["read"] >= self.budget.max_reads:
                            raise ValueError("read limit")
                        counts["read"] += 1
                        schema = json.loads(workspace.read_text("schema.json"))
                        allowed = {name:set(cols)|{""} for name,cols in schema.items()}
                        result = run_query(workspace._root/"database.sqlite",action.argument,
                                           budget=task.resource_budget,allowed_columns=allowed)
                        data = {"columns":result.columns,"rows":result.rows}
                        if len(json.dumps(data,allow_nan=False).encode()) > 16_384:
                            raise ValueError("preview response limit")
                        add("sql_preview","ok",query_sha256=sha(action.argument),rows=len(result.rows))
                        observations.append({"status":"ok","action":"sql_preview",**data})
                    elif action.kind == "test_public" and task.expected_output.kind == "file_state" and draft:
                        if counts["read"] >= self.budget.max_reads:
                            raise ValueError("read limit")
                        counts["read"] += 1
                        cases=json.loads(workspace.read_text("public_cases.json"))
                        result=execute(draft,[c["input"] for c in cases],task.resource_budget,image=self.image)
                        if result.outputs is None:
                            add("test_public","blocked",reason=result.status)
                            observations.append({"status":"blocked","action":"test_public","reason":result.status})
                        else:
                            passed=sum(o["ok"] and strict_json_equal(o["value"],c["expected"]) for o,c in zip(result.outputs,cases))
                            add("test_public","ok",passed=passed,total=len(cases))
                            observations.append({"status":"ok","action":"test_public","passed":passed,"total":len(cases)})
                    else:
                        raise ValueError("unsupported preview")
                elif action.kind == "submit":
                    expected={"sql_rows":"sql","file_state":"python","structured_json":"json"}.get(task.expected_output.kind)
                    candidate=action.argument or (draft if expected=="python" else "")
                    if action.submission!=expected or not candidate.strip():
                        raise ValueError("invalid submission")
                    add("submit","ok",submission=expected,candidate_sha256=sha(candidate))
                    return Proposal(expected,candidate)
                elif action.kind == "abstain":
                    add("abstain","ok")
                    return Proposal("abstain",reason="policy_abstained")
            except (QueryRejected,ValueError,TypeError,KeyError,OSError,RecursionError):
                # Do not log raw arguments or exception text. A rejected attempt uses a step.
                add(action.kind,"rejected")
                observations.append({"status":"rejected","action":action.kind})
        return stopped("step_budget_exhausted")

class PreviewSQLPolicy:
    """Hand-written public SQL rules with an inspect/preview/submit trajectory.

    Intentionally limited to familiar analytics families. Not an LLM or trained policy.
    """
    label="deterministic_sql_preview_v1"
    QUERIES={
        "analytics.duplicate_events":"SELECT event_key,event_type,count(1) duplicate_count FROM events GROUP BY 1,2 HAVING count(1)>1 ORDER BY 1,2",
        "analytics.running_revenue":"SELECT order_date,sum(amount_cents) daily_cents,sum(sum(amount_cents)) OVER (ORDER BY order_date) running_cents FROM orders WHERE status='paid' GROUP BY order_date ORDER BY order_date",
        "analytics.regional_average":"SELECT region, count(1) AS order_count, AVG(amount_cents) AS avg_cents FROM customers JOIN orders USING(customer_id) WHERE status='paid' GROUP BY region ORDER BY region",
        "analytics.ranked_orders":"SELECT customer_id,order_id,amount_cents,position FROM (SELECT customer_id,order_id,amount_cents,row_number() OVER(PARTITION BY customer_id ORDER BY amount_cents DESC,order_id) position FROM orders WHERE status='paid') WHERE position<=2 ORDER BY customer_id,position",
    }
    def step(self, task, observations):
        query=self.QUERIES.get(task.family)
        if not query:
            return Action("abstain")
        if not observations:
            return Action("read","schema.json")
        if len(observations)==1:
            return Action("sql_preview",query)
        if observations[-1]["status"]=="ok":
            return Action("submit",query,"sql")
        return Action("abstain")
