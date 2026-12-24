"""Observable failure taxonomy and review overlay; no speculative model reasoning."""
from __future__ import annotations
from collections import Counter,defaultdict

CATEGORIES=("success","incomplete_execution","invalid_action","sql_rejected","incorrect_sql_result",
            "incorrect_structured_output","executable_case_failure","execution_timeout",
            "output_limit","environment_blocked","execution_error","constraint_violation","unclassified")
REVIEW_ONLY=("incorrect_reasoning","missing_domain_knowledge","incorrect_tool_selection",
             "context_management_failure","hallucination","resource_exhaustion","reward_hacking",
             "ambiguous_or_defective_task")
def classify(r: dict) -> dict:
    s=r.get("score");status=r["status"]
    if s and s["passed"]:category="success"
    elif status in ("docker_unavailable","cleanup_unconfirmed") or r.get("reason") in ("network not authorized","API key missing","invalid or unavailable provider response"):category="environment_blocked"
    elif status=="timeout" or r.get("reason")=="agent_deadline":category="execution_timeout"
    elif status=="output_limit":category="output_limit"
    elif status in ("execution_failed","invalid_output"):category="execution_error"
    elif status in ("invalid_proposal","invalid_candidate"):category="constraint_violation"
    elif r.get("invalid_actions",0)>0 and s is None:category="invalid_action"
    elif status=="abstained":category="incomplete_execution"
    elif s and r.get("proposal_kind")=="sql":
        category="sql_rejected" if s["reason"]=="query rejected" else "incorrect_sql_result"
    elif s and r.get("proposal_kind")=="json":category="incorrect_structured_output"
    elif s and r.get("proposal_kind")=="python":category="executable_case_failure"
    else:category="unclassified"
    return {"task_id":r["task_id"],"agent":r["agent"],"family":r["family"],"domain":r.get("domain"),
            "difficulty":r.get("declared_difficulty"),"category":category,
            "evidence":{"status":status,"score_reason":s["reason"] if s else None,
                        "invalid_actions":r.get("invalid_actions",0)},
            "method":"deterministic_observable","needs_human_review":category not in ("success","environment_blocked","execution_timeout","output_limit")}

def failure_report(records: list[dict],reviews=None):
    rows=[classify(r) for r in records]
    keys={(r["task_id"],r["agent"]) for r in rows}
    if len(keys)!=len(rows):raise ValueError("duplicate evaluation outcome")
    overlay={}
    for r in reviews or []:
        if (set(r)!={"task_id","agent","reviewer","category","rationale"} or
            r["category"] not in CATEGORIES+REVIEW_ONLY or
            not isinstance(r["reviewer"],str) or not r["reviewer"].strip() or
            not isinstance(r["rationale"],str) or not 1<=len(r["rationale"].strip())<=2000):
            raise ValueError("invalid human review")
        key=(r["task_id"],r["agent"])
        if key not in keys or key in overlay:raise ValueError("unknown or duplicate review")
        overlay[key]=r
    groups=defaultdict(Counter)
    for r in rows:
        review=overlay.get((r["task_id"],r["agent"]))
        if review:r["human_review"]=review
        groups[(r["agent"],r["domain"],r["difficulty"])][r["category"]]+=1
    return {"count":len(rows),"categories":dict(Counter(r["category"] for r in rows)),
            "review_queue":sum(r["needs_human_review"] and "human_review" not in r for r in rows),
            "human_reviews":len(overlay),
            "by_agent_domain_difficulty":[{"agent":a,"domain":d,"difficulty":l,"counts":dict(c)}
                                          for (a,d,l),c in sorted(groups.items(),key=lambda x:str(x[0]))],
            "observations":rows,
            "scope":"observable failure evidence only; reasoning, hallucination and other causal labels require human review"}
