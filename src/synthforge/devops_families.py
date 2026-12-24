"""Offline, synthetic DevOps incident/report tasks with executable independent controls.

No live infrastructure, real clusters, or external services. Each scenario is a
bounded JSON input and exact structured answer, evaluated entirely offline.
"""
from __future__ import annotations
import random
from .materials import Blueprint,PythonCase,PythonMaterial

DEVOPS_FAMILIES=(
    "devops.dependency_impact","devops.telemetry_regression","devops.deployment_audit",
    "devops.circuit_breaker","devops.resource_pressure",
)

def devops_blueprint(family:str,seed:int)->Blueprint:
    rng=random.Random(seed)
    if family==DEVOPS_FAMILIES[0]:
        title="Trace downstream service impact"
        instructions=("Given dependencies mapping service names to services they require and failed_services, "
            "return JSON object with direct_failures (sorted unique original failures) and impacted_services "
            "(all other services transitively depending on a failure, sorted). Do not classify independent services as impacted.")
        graph={"gateway":["checkout","catalog"],"checkout":["payments","inventory"],"catalog":["cache"],
               "payments":["ledger"],"inventory":["warehouse"],"ledger":[],"warehouse":[],"cache":[],"metrics":[]}
        failed=[rng.choice(["ledger","warehouse","cache","payments"])]
        if seed%3==0:failed.append("inventory")
        data={"dependencies":graph,"failed_services":failed,"incident_id":f"INC-{seed:010d}"}
        # Independent oracle uses transitive fixed-point propagation.
        affected=set(failed)
        while True:
            next_set=affected|{s for s,ds in graph.items() if affected.intersection(ds)}
            if next_set==affected:break
            affected=next_set
        expected={"direct_failures":sorted(set(failed)),"impacted_services":sorted(affected-set(failed))}
        reference="""def solve(payload):
    seen=set(payload['failed_services'])
    queue=list(seen)
    reverse={}
    for service,deps in payload['dependencies'].items():
        for dep in deps:
            reverse.setdefault(dep,[]).append(service)
    for dep in queue:
        for service in reverse.get(dep,[]):
            if service not in seen:
                queue.append(service);seen.add(service)
    return {'direct_failures':sorted(set(payload['failed_services'])),
            'impacted_services':sorted(seen-set(payload['failed_services']))}
"""
        difficulty=4
    elif family==DEVOPS_FAMILIES[1]:
        title="Identify canary latency and error regressions"
        instructions=("For each service calculate baseline/canary p95 latency by nearest rank: sorted values at "
            "ceil(0.95*n)-1. Flag 'latency' when canary p95 is at least 125% of baseline; flag 'errors' when "
            "canary error rate minus baseline error rate is at least 2 percentage points. Error samples contain "
            "positive request counts. Return {'regressions':[{'service', 'baseline_p95_ms', 'canary_p95_ms', "
            "'flags'}]} only flagged services, sorted by service, flags sorted alphabetically. Use exact integers.")
        rows=[]
        for i,name in enumerate(("auth","checkout","search","worker")):
            base=[rng.randint(80,110)+i*8 for _ in range(20)]
            can=[x+(65 if i==1 else 4) for x in base]
            rows.append({"service":name,"baseline_ms":base,"canary_ms":can,
                         "baseline_errors":1,"baseline_requests":100,
                         "canary_errors":5 if i in (1,3) else 1,"canary_requests":100})
        data={"services":rows}
        import math
        out=[]
        for row in rows:
            a,b=(sorted(row[k])[math.ceil(.95*len(row[k]))-1] for k in ("baseline_ms","canary_ms"))
            flags=[]
            if b*4>=a*5:flags.append("latency")
            # Rational comparison avoids floating-point threshold drift.
            if (row["canary_errors"]*row["baseline_requests"]-row["baseline_errors"]*row["canary_requests"])*100 >= 2*row["canary_requests"]*row["baseline_requests"]:
                flags.append("errors")
            if flags:out.append({"service":row["service"],"baseline_p95_ms":a,"canary_p95_ms":b,"flags":sorted(flags)})
        expected={"regressions":sorted(out,key=lambda x:x["service"])}
        reference="""def solve(payload):
    output=[]
    for s in sorted(payload['services'],key=lambda s:s['service']):
        def percentile(values):
            return sorted(values)[(95*len(values)+99)//100-1]
        base=percentile(s['baseline_ms']);canary=percentile(s['canary_ms'])
        flags=[]
        from fractions import Fraction
        if Fraction(s['canary_errors'],s['canary_requests'])-Fraction(s['baseline_errors'],s['baseline_requests'])>=Fraction(2,100):
            flags.append('errors')
        if Fraction(canary,base)>=Fraction(5,4): flags.append('latency')
        if flags: output.append({'service':s['service'],'baseline_p95_ms':base,'canary_p95_ms':canary,'flags':flags})
    return {'regressions':output}
"""
        difficulty=3
    elif family==DEVOPS_FAMILIES[2]:
        title="Audit an offline deployment manifest"
        instructions=("Inspect the synthetic deployment objects. Each violation is one report item with service and code: "
            "replicas_min if replicas<2; mutable_image if image has no explicit tag or tag is 'latest'; "
            "probe_port if readiness_port differs from target_port; memory_limit if memory_request_mib exceeds "
            "memory_limit_mib. Images have simple name[:tag] form. Report all violations in {'violations': "
            "[{'service','code'}]} sorted by (service,code).")
        rows=[{"service":"api","replicas":1,"image":"api:latest","readiness_port":8081,"target_port":8080,"memory_request_mib":256,"memory_limit_mib":512},
              {"service":"cache","replicas":2,"image":"cache:2.1","readiness_port":6379,"target_port":6379,"memory_request_mib":512,"memory_limit_mib":256},
              {"service":"worker","replicas":rng.randint(1,4),"image":"worker:3.0","readiness_port":9000,"target_port":9000,"memory_request_mib":128,"memory_limit_mib":512},
              {"service":"search","replicas":3,"image":"search","readiness_port":9200,"target_port":9200,"memory_request_mib":256,"memory_limit_mib":512}]
        data={"deployments":rows,"revision":f"rev-{seed:010d}"}
        rules=(("replicas_min",lambda s:s["replicas"]<2),("mutable_image",lambda s:":" not in s["image"] or s["image"].endswith(":latest")),
               ("probe_port",lambda s:s["readiness_port"]!=s["target_port"]),("memory_limit",lambda s:s["memory_request_mib"]>s["memory_limit_mib"]))
        expected={"violations":sorted(({"service":s["service"],"code":code} for s in rows for code,check in rules if check(s)),key=lambda x:(x["service"],x["code"]))}
        reference="""def solve(payload):
    result=[]
    for d in payload['deployments']:
        codes=[]
        name,sep,tag=d['image'].partition(':')
        if not sep or tag=='latest':codes.append('mutable_image')
        if d['target_port']!=d['readiness_port']:codes.append('probe_port')
        if d['memory_limit_mib']<d['memory_request_mib']:codes.append('memory_limit')
        if d['replicas']<2:codes.append('replicas_min')
        result.extend({'service':d['service'],'code':c} for c in codes)
    return {'violations':sorted(result,key=lambda x:(x['service'],x['code']))}
"""
        difficulty=2
    elif family==DEVOPS_FAMILIES[3]:
        title="Replay circuit breaker request outcomes"
        instructions=("Circuit breaker starts closed. Consecutive admitted failures reach failure_threshold: open immediately. "
            "Block exactly the next cooldown_requests requests (do not inspect their outcomes). The next request is a "
            "half-open trial: on success close and reset failures; on failure open for another cooldown. A success while "
            "closed resets consecutive failures. Return {'admitted_request_ids','blocked_request_ids','final_state'}; "
            "IDs in input order. At end state is 'open' if cooldown still has requests remaining, 'half_open' if cooldown "
            "just ended and trial not yet made, otherwise 'closed'.")
        threshold=2+seed%2;cooldown=2+seed%3
        outcomes=[False]*threshold+[True]*cooldown+[False]+[False]*cooldown+[True,True,False]
        outcomes += [rng.choice([True,False]) for _ in range(5)]
        rows=[{"id":i+1,"upstream_success":v} for i,v in enumerate(outcomes)]
        data={"failure_threshold":threshold,"cooldown_requests":cooldown,"requests":rows}
        admitted=[];blocked=[];remaining=0;state="closed";streak=0
        for request in rows:
            if state=="open":
                blocked.append(request["id"]);remaining-=1
                if remaining==0:state="half_open"
                continue
            admitted.append(request["id"])
            if request["upstream_success"]:state="closed";streak=0
            else:
                streak+=1
                if state=="half_open" or streak>=threshold:state="open";remaining=cooldown;streak=0
        expected={"admitted_request_ids":admitted,"blocked_request_ids":blocked,"final_state":state}
        reference="""def solve(payload):
    # Index-based cooldown boundary; separate from countdown oracle.
    open_until=None;consecutive=0;ok=[];blocked=[]
    for i,r in enumerate(payload['requests']):
        if open_until is not None and i<open_until:
            blocked.append(r['id']);continue
        trial=open_until is not None
        ok.append(r['id'])
        if r['upstream_success']:
            open_until=None;consecutive=0
        else:
            consecutive+=1
            if trial or consecutive>=payload['failure_threshold']:
                open_until=i+1+payload['cooldown_requests'];consecutive=0
    state='closed' if open_until is None else 'open' if len(payload['requests'])<open_until else 'half_open'
    return {'admitted_request_ids':ok,'blocked_request_ids':blocked,'final_state':state}
"""
        difficulty=4
    elif family==DEVOPS_FAMILIES[4]:
        title="Detect sustained resource saturation"
        instructions=("Each service has CPU and memory utilization integer percentages sampled at equal intervals. "
            "For each (service,resource), flag if at least three consecutive samples are >=90. Report first zero-based "
            "start index of any such streak and peak_pct across the whole series. Return {'alerts':[{'service',"
            "'resource','first_start_index','peak_pct'}]} sorted by service then resource. Isolated spikes do not qualify.")
        rows=[{"service":"worker","cpu":[45,92,95,90,30,97],"memory":[rng.randint(40,80),91,40,96,94,93]},
              {"service":"api","cpu":[91,60,91,60,91,60],"memory":[88,89,90,89,90,89]},
              {"service":"cache","cpu":[rng.randint(20,70),80,70,95,95,90],"memory":[50,51,52,53,54,55]}]
        data={"services":rows,"sample_interval_seconds":30}
        alerts=[]
        for s in rows:
            for resource in ("cpu","memory"):
                values=s[resource]
                run=0
                for index,value in enumerate(values):
                    run=run+1 if value>=90 else 0
                    if run==3:
                        alerts.append({"service":s["service"],"resource":resource,"first_start_index":index-2,"peak_pct":max(values)})
                        break
        expected={"alerts":sorted(alerts,key=lambda x:(x["service"],x["resource"]))}
        reference="""def solve(payload):
    result=[]
    for service in sorted(payload['services'],key=lambda x:x['service']):
        for resource in ['cpu','memory']:
            values=service[resource]
            first=next((i for i in range(len(values)-2) if min(values[i:i+3])>=90),None)
            if first is not None:
                result.append({'service':service['service'],'resource':resource,'first_start_index':first,'peak_pct':max(values)})
    return {'alerts':result}
"""
        difficulty=3
    else:
        raise ValueError("unknown DevOps family")
    starter="def solve(payload):\n    return {}\n"
    return Blueprint(family,"devops_reliability","offline_incident_analysis",title,instructions,difficulty,
                     PythonMaterial(starter,reference,(PythonCase("synthetic_incident",data,expected,False),),submission="json"))
