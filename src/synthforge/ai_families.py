"""Offline AI engineering tasks: retrieval, budgets, routing, evidence and schema repair."""
from __future__ import annotations
import random
from .materials import Blueprint,PythonCase,PythonMaterial

AI_FAMILIES=("ai.retrieval_ranking","ai.context_budget","ai.tool_routing","ai.citation_audit","ai.structured_response")

def ai_blueprint(family:str,seed:int)->Blueprint:
    r=random.Random(seed)
    if family==AI_FAMILIES[0]:
        title="Repair retrieval ranking on synthetic passages"
        instructions=("Query and passages are provided. Tokenize lowercase ASCII letters/digits into unique word sets. "
            "Score passage by number of unique query tokens present; exclude zero scores. Rank descending score, "
            "then ascending passage_id. Return {'retrieved':[{'passage_id','score'}]} top_k only.")
        query="storage retry timeout"
        passages=[{"passage_id":"D1","text":f"storage retry timeout record {seed}"},
                  {"passage_id":"D2","text":"retry timeout"},{"passage_id":"D3","text":"storage storage storage"},
                  {"passage_id":"D4","text":"billing price"},{"passage_id":"D5","text":"timeout retry"},
                  {"passage_id":"D6","text":"retry retry"}]
        k=3+seed%2
        r.shuffle(passages)
        expected={"retrieved":[dict(passage_id=i,score=s) for i,s in [("D1",3),("D2",2),("D5",2),("D3",1)][:k]]}
        reference="""def solve(payload):
    import re
    tokenize=lambda s:set(re.findall('[a-z0-9]+',s.lower()))
    q=tokenize(payload['query'])
    ranked=[]
    for p in payload['passages']:
        score=len(q & tokenize(p['text']))
        if score:ranked.append((-score,p['passage_id']))
    return {'retrieved':[dict(passage_id=i,score=-s) for s,i in sorted(ranked)[:payload['top_k']]]}
"""
        data={"query":query,"passages":passages,"top_k":k};difficulty=3
    elif family==AI_FAMILIES[1]:
        title="Pack retrieval context under a token budget"
        instructions=("Given candidate chunks with unique chunk_id, rank (integer), token_count and allowed flag, "
            "process ascending rank then chunk_id. Skip disallowed or chunks that do not fit; keep scanning. "
            "Return {'selected_ids':[...], 'used_tokens':int, 'remaining_tokens':int} in selection order. "
            "Token counts are provided synthetic estimates, not tokenizer measurements.")
        budget=12+r.randrange(3)
        chunks=[{"chunk_id":"C1","rank":1,"token_count":5,"allowed":True},
                {"chunk_id":"C2","rank":2,"token_count":100,"allowed":True},
                {"chunk_id":"C3","rank":2,"token_count":4,"allowed":False},
                {"chunk_id":"C4","rank":3,"token_count":4,"allowed":True},
                {"chunk_id":"C5","rank":3,"token_count":3,"allowed":True},
                {"chunk_id":"C6","rank":4,"token_count":2,"allowed":True}]
        chosen=["C1","C4","C5"]+(["C6"] if budget>=14 else [])
        used=14 if budget>=14 else 12
        expected={"selected_ids":chosen,"used_tokens":used,"remaining_tokens":budget-used}
        r.shuffle(chunks);data={"token_budget":budget,"chunks":chunks,"case_id":f"CTX-{seed}"}
        reference="""def solve(payload):
    selected=[];left=payload['token_budget']
    for c in sorted(payload['chunks'],key=lambda x:(x['rank'],x['chunk_id'])):
        if c['allowed'] and c['token_count']<=left:
            selected.append(c['chunk_id']);left-=c['token_count']
    return dict(selected_ids=selected,used_tokens=payload['token_budget']-left,remaining_tokens=left)
"""
        difficulty=3
    elif family==AI_FAMILIES[2]:
        title="Route tool calls using explicit permissions"
        instructions=("For each request select the allowed tool matching intent exactly, else 'abstain'. Tools marked "
            "requires_approval need request approved=true; tools marked write=true are denied in read_only mode "
            "even with approval. If multiple allowed matches use alphabetical tool name. Return "
            "{'routes':[{'request_id','tool'}]} sorted by request_id. This is an offline routing simulation; do not execute tools.")
        tools=[{"name":"search","intent":"lookup","requires_approval":False,"write":False},
               {"name":"audit","intent":"lookup","requires_approval":False,"write":False},
               {"name":"update","intent":"modify","requires_approval":True,"write":True},
               {"name":"export","intent":"export","requires_approval":True,"write":False}]
        requests=[{"request_id":"R1","intent":"lookup","approved":False,"read_only":True},
                  {"request_id":"R2","intent":"modify","approved":True,"read_only":True},
                  {"request_id":"R3","intent":"modify","approved":True,"read_only":False},
                  {"request_id":"R4","intent":"export","approved":False,"read_only":False},
                  {"request_id":"R5","intent":"export","approved":True,"read_only":False},
                  {"request_id":"R6","intent":"unknown","approved":True,"read_only":False}]
        data={"tools":tools,"requests":requests,"scenario":f"ROUTE-{seed}"}
        r.shuffle(tools);r.shuffle(requests)
        expected={"routes":[dict(request_id=f"R{i}",tool=t) for i,t in enumerate(("audit","abstain","update","abstain","export","abstain"),1)]}
        reference="""def solve(payload):
    output=[]
    for r in sorted(payload['requests'],key=lambda r:r['request_id']):
        eligible=sorted(t['name'] for t in payload['tools'] if t['intent']==r['intent'] and
                        (not t['requires_approval'] or r['approved']) and (not t['write'] or not r['read_only']))
        output.append(dict(request_id=r['request_id'],tool=eligible[0] if eligible else 'abstain'))
    return {'routes':output}
"""
        difficulty=3
    elif family==AI_FAMILIES[3]:
        title="Audit evidence citations in structured claims"
        instructions=("Claims specify source_id, field, and value. Sources contain factual key/value records. Label "
            "each claim 'missing_source' if source_id absent, 'missing_field' if source lacks field, 'supported' "
            "if EXACT value and type match, else 'contradicted'. Return {'audit':[{'claim_id','status'}]} sorted "
            "by claim_id. This validates structured evidence, not free-text factuality.")
        v=r.randint(2,100)
        sources=[{"source_id":"S1","fields":{"limit":v,"enabled":True}},{"source_id":"S2","fields":{"limit":v+1,"name":"cache"}}]
        claims=[{"claim_id":"C1","source_id":"S1","field":"limit","value":v},
                {"claim_id":"C2","source_id":"S2","field":"limit","value":v},
                {"claim_id":"C3","source_id":"S1","field":"enabled","value":1},
                {"claim_id":"C4","source_id":"S9","field":"limit","value":v},
                {"claim_id":"C5","source_id":"S2","field":"enabled","value":True},
                {"claim_id":"C6","source_id":"S2","field":"name","value":"cache"}]
        r.shuffle(claims);data={"sources":sources,"claims":claims}
        expected={"audit":[dict(claim_id=f"C{i}",status=s) for i,s in enumerate(("supported","contradicted","contradicted","missing_source","missing_field","supported"),1)]}
        reference="""def solve(payload):
    records={s['source_id']:s['fields'] for s in payload['sources']}
    out=[]
    for c in sorted(payload['claims'],key=lambda x:x['claim_id']):
        fields=records.get(c['source_id'])
        if fields is None:status='missing_source'
        elif c['field'] not in fields:status='missing_field'
        else:
            v=fields[c['field']]
            status='supported' if type(v) is type(c['value']) and v==c['value'] else 'contradicted'
        out.append(dict(claim_id=c['claim_id'],status=status))
    return {'audit':out}
"""
        difficulty=4
    elif family==AI_FAMILIES[4]:
        title="Repair structured model response validation"
        instructions=("Repair solve(payload). Input is {'records':list}. For each record require exactly keys id, score, "
            "approved. id is nonempty stripped string (no surrounding whitespace), score is integer 0..100 "
            "(bool invalid), approved is bool. Keep valid original records in input order; return "
            "{'valid':[...], 'invalid_indices':[zero-based indices]}. Do not coerce types.")
        good=lambda i,s,a:{"id":i,"score":s,"approved":a}
        cases_in=[{"records":[good("a",r.randint(0,100),True),good("b",r.randint(0,100),bool(seed%2))]},
                  {"records":[good("b",True,False),good("x",0,True),good("c",101,False)]},
                  {"records":[good(" x",12,True),good("",5,False),{"id":"d","score":7,"approved":1}]},
                  {"records":[{"id":"a","score":90,"approved":True,"extra":1},None,good("b",r.randint(0,100),False)]},
                  {"records":[]}]
        cases=[]
        for i,p in enumerate(cases_in):
            valid=[];invalid=[]
            for j,x in enumerate(p["records"]):
                okay=(isinstance(x,dict) and set(x)=={"id","score","approved"} and type(x["id"]) is str
                      and bool(x["id"]) and x["id"].strip()==x["id"] and type(x["score"]) is int
                      and 0<=x["score"]<=100 and type(x["approved"]) is bool)
                if okay:valid.append(x)
                else:invalid.append(j)
            cases.append(PythonCase(f"case_{i+1}",p,{"valid":valid,"invalid_indices":invalid},i==0))
        reference="""def solve(payload):
    result={'valid':[],'invalid_indices':[]}
    for pos,r in enumerate(payload['records']):
        if not isinstance(r,dict) or sorted(r)!=['approved','id','score']:
            result['invalid_indices'].append(pos);continue
        i,s,a=r['id'],r['score'],r['approved']
        if isinstance(i,str) and i.strip() and i==i.strip() and type(s)==int and s in range(101) and type(a)==bool:
            result['valid'].append(r)
        else:result['invalid_indices'].append(pos)
    return result
"""
        starter="def solve(payload):\n    return {'valid':payload['records'],'invalid_indices':[]}\n"
        return Blueprint(family,"ai_engineering","offline_agent_quality",title,instructions,3,PythonMaterial(starter,reference,tuple(cases)))
    else:raise ValueError("unknown AI family")
    return Blueprint(family,"ai_engineering","offline_agent_quality",title,instructions,difficulty,
                     PythonMaterial("def solve(payload):\n    return {}\n",reference,(PythonCase("ai_report",data,expected),),submission="json"))
