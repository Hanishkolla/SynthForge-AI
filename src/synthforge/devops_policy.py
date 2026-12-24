"""A deliberately limited public-artifact policy, independent from private generators."""
import json
from .trajectory import Action

class DevOpsPolicy:
    label="deterministic_devops_rules_v1"
    def step(self,task,observations):
        if task.family not in ("devops.dependency_impact","devops.deployment_audit","devops.resource_pressure"):
            return Action("abstain")
        if not observations:return Action("read","input.json")
        if observations[-1]["status"]!="ok":return Action("abstain")
        p=json.loads(observations[0]["content"])
        if task.family=="devops.dependency_impact":
            roots=set(p["failed_services"])
            def affected(node,visited):
                if node in roots:return True
                if node in visited:return False
                return any(affected(d,visited|{node}) for d in p["dependencies"][node])
            result={"direct_failures":sorted(roots),"impacted_services":sorted(n for n in p["dependencies"] if n not in roots and affected(n,set()))}
        elif task.family=="devops.deployment_audit":
            issues=[]
            for d in p["deployments"]:
                checks={"replicas_min":d["replicas"]<2,"probe_port":d["readiness_port"]!=d["target_port"],
                        "mutable_image":d["image"].split(":")[-1]=="latest" or ":" not in d["image"],
                        "memory_limit":d["memory_request_mib"]>d["memory_limit_mib"]}
                issues.extend({"service":d["service"],"code":k} for k,v in checks.items() if v)
            result={"violations":sorted(issues,key=lambda x:(x["service"],x["code"]))}
        else:
            items=[]
            for s in p["services"]:
                for resource in ["cpu","memory"]:
                    v=s[resource]
                    for i,(a,b,c) in enumerate(zip(v,v[1:],v[2:])):
                        if a>=90 and b>=90 and c>=90:
                            items.append({"service":s["service"],"resource":resource,"first_start_index":i,"peak_pct":max(v)})
                            break
            result={"alerts":sorted(items,key=lambda x:(x["service"],x["resource"]))}
        return Action("submit",json.dumps(result),"json")
