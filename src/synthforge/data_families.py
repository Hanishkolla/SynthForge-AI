"""Synthetic ETL and data quality task families, with independent expected outputs."""
from __future__ import annotations
from collections import defaultdict
from decimal import Decimal, InvalidOperation
import random
from .materials import Blueprint, PythonCase, PythonMaterial

DATA_FAMILIES = (
    "data.latest_record_dedup", "data.incremental_upsert", "data.schema_evolution",
    "data.quality_quarantine", "data.reconciliation_report",
)

def data_blueprint(family: str, seed: int) -> Blueprint:
    r=random.Random(seed)
    submission="python"
    if family == DATA_FAMILIES[0]:
        title="Deduplicate late-arriving records"
        text="solve(payload) receives rows with key, ts (integer), ingest_id (integer), and value. Keep the record with greatest (ts, ingest_id) for each key; return list of original records sorted by key."
        row=lambda k,t,i,v:{"key":k,"ts":t,"ingest_id":i,"value":v}
        cases=[{"rows":[row("a",1,1,r.randint(1,100000))]},{"rows":[row("a",3,1,9),row("a",1,2,0)]},
               {"rows":[row("b",2,3,4),row("a",2,3,8),row("b",2,4,9)]},
               {"rows":[row(str(i%3),r.randint(1,5),i,r.randint(1,100)) for i in range(12)]},{"rows":[]}]
        def oracle(p):
            return [max((x for x in p["rows"] if x["key"]==k),key=lambda x:(x["ts"],x["ingest_id"])) for k in sorted({x["key"] for x in p["rows"]})]
        starter="""def solve(payload):
    latest={r['key']:r for r in payload['rows']}
    return [latest[k] for k in sorted(latest)]
"""
        reference="""def solve(payload):
    latest={}
    for row in payload['rows']:
        k=row['key']
        if k not in latest or (row['ts'],row['ingest_id'])>(latest[k]['ts'],latest[k]['ingest_id']):
            latest[k]=row
    return [latest[k] for k in sorted(latest)]
"""
    elif family == DATA_FAMILIES[1]:
        title="Repair version-aware incremental upserts"
        text="solve(payload) receives existing and incoming rows with key, version, value, deleted boolean. For each key keep greatest version; on ties keep first occurrence (existing before incoming, incoming original order). A winning tombstone removes key; it must still suppress older updates. Return surviving original rows sorted by key."
        row=lambda k,v,x,d=False:{"key":k,"version":v,"value":x,"deleted":d}
        cases=[{"existing":[row("a",1,1)],"incoming":[row("a",2,r.randint(1,100000))]},
               {"existing":[row("a",5,5)],"incoming":[row("a",3,3)]},
               {"existing":[row("a",1,2)],"incoming":[row("a",5,None,True),row("a",3,9)]},
               {"existing":[row("a",2,1)],"incoming":[row("a",2,8),row("b",1,r.randint(1,90))]},
               {"existing":[],"incoming":[row("z",8,None,True),row("z",9,8),row("z",7,3)]}]
        def oracle(p):
            data=p["existing"]+p["incoming"]
            winners=[max((x for x in data if x["key"]==k),key=lambda x:x["version"]) for k in sorted({x["key"] for x in data})]
            return [x for x in winners if not x["deleted"]]
        starter="""def solve(payload):
    state={r['key']:r for r in payload['existing']}
    for r in payload['incoming']:
        if r['deleted']: state.pop(r['key'],None)
        else: state[r['key']]=r
    return [state[k] for k in sorted(state)]
"""
        reference="""def solve(payload):
    state={}
    for row in payload['existing']+payload['incoming']:
        key=row['key']
        if key not in state or row['version']>state[key]['version']:
            state[key]=row
    return [state[k] for k in sorted(state) if not state[k]['deleted']]
"""
    elif family == DATA_FAMILIES[2]:
        title="Normalize versioned source schemas"
        text="solve(payload) receives rows with version 1 (id, amount_cents integer), or version 2 (customer_id, amount_dollars string exactly digits dot two digits). Version must be an integer (not boolean). IDs must be nonblank strings; amounts nonnegative, v1 excludes boolean. Unknown/invalid rows rejected by original zero-based index. Return {'valid':[{'id','amount_cents'}] in input order,'rejected':[indices]}."
        cases=[{"rows":[{"version":1,"id":"a","amount_cents":r.randint(1,100000)}]},
               {"rows":[{"version":2,"customer_id":"b","amount_dollars":"1.01"},{"version":2,"customer_id":"c","amount_dollars":"0.1"}]},
               {"rows":[{"version":1,"id":"x","amount_cents":True},{"version":3,"id":"y","amount_cents":1},{"version":True,"id":"z","amount_cents":1}]},
               {"rows":[{"version":2,"customer_id":"x","amount_dollars":f"{r.randint(1,99)}.05"},{"version":1,"id":" ","amount_cents":4},{"version":1,"id":"z","amount_cents":-1}]},
               {"rows":[{"version":2,"customer_id":"z","amount_dollars":"-1.00"},{"version":1,"id":"v","amount_cents":0}]}]
        import re
        def oracle(p):
            valid=[];reject=[]
            for i,x in enumerate(p["rows"]):
                version=x.get("version"); ident=x.get("id" if version==1 else "customer_id")
                if type(version) is not int: reject.append(i);continue
                a=None
                if version==1 and type(x.get("amount_cents")) is int: a=x["amount_cents"]
                if version==2 and type(x.get("amount_dollars")) is str and re.fullmatch(r"[0-9]+\.[0-9]{2}",x["amount_dollars"]):
                    a=int(Decimal(x["amount_dollars"])*100)
                if type(ident) is str and ident.strip() and a is not None and a>=0: valid.append({"id":ident,"amount_cents":a})
                else: reject.append(i)
            return {"valid":valid,"rejected":reject}
        starter="""def solve(payload):
    valid=[]; rejected=[]
    for i,r in enumerate(payload['rows']):
        if 'id' in r: valid.append({'id':r['id'],'amount_cents':r['amount_cents']})
        else: rejected.append(i)
    return {'valid':valid,'rejected':rejected}
"""
        reference="""import re
def solve(payload):
    valid=[]; rejected=[]
    for i,row in enumerate(payload['rows']):
        v=row.get('version'); ident=row.get('id' if v==1 else 'customer_id'); a=None
        if type(v) is not int: rejected.append(i); continue
        if v==1 and type(row.get('amount_cents')) is int: a=row['amount_cents']
        if v==2:
            d=row.get('amount_dollars')
            if type(d) is str and re.fullmatch(r'[0-9]+\\.[0-9]{2}',d):
                whole,cents=d.split('.'); a=int(whole)*100+int(cents)
        if type(ident) is str and ident.strip() and a is not None and a>=0:
            valid.append({'id':ident,'amount_cents':a})
        else: rejected.append(i)
    return {'valid':valid,'rejected':rejected}
"""
    elif family == DATA_FAMILIES[3]:
        title="Enforce data quality and quarantine invalid records"
        text="solve(payload) receives rows with id, sku and price_cents. Reject missing/blank id or sku with reason 'missing'; otherwise reject nonpositive or noninteger price (boolean invalid) with reason 'price'; otherwise reject repeated ID after first valid row with reason 'duplicate'. Return {'valid': original valid rows in order, 'rejected':[{'index','reason'}] in order}."
        cases=[{"rows":[{"id":"1","sku":"a","price_cents":r.randint(1,100000)}]},
               {"rows":[{"id":"1","sku":"a","price_cents":0},{"id":"1","sku":"a","price_cents":5}]},
               {"rows":[{"id":"1","sku":"a","price_cents":True},{"id":"2","price_cents":1}]},
               {"rows":[{"id":"x","sku":"a","price_cents":r.randint(1,99)},{"id":"x","sku":"b","price_cents":3},{"id":"y","sku":" ","price_cents":0}]},
               {"rows":[]}]
        def oracle(p):
            valid=[]; rejected=[]
            for i,x in enumerate(p["rows"]):
                fields=(x.get("id"),x.get("sku"))
                if any(type(y) is not str or not y.strip() for y in fields): reason="missing"
                elif type(x.get("price_cents")) is not int or x["price_cents"]<=0: reason="price"
                elif any(y["id"]==x["id"] for y in valid): reason="duplicate"
                else: valid.append(x);continue
                rejected.append({"index":i,"reason":reason})
            return {"valid":valid,"rejected":rejected}
        starter="""def solve(payload):
    return {'valid':[r for r in payload['rows'] if r.get('id') and r.get('sku')], 'rejected':[]}
"""
        reference="""def solve(payload):
    seen=set(); valid=[]; rejected=[]
    for i,row in enumerate(payload['rows']):
        if not all(type(row.get(k)) is str and row[k].strip() for k in ('id','sku')): reason='missing'
        elif type(row.get('price_cents')) is not int or row['price_cents']<=0: reason='price'
        elif row['id'] in seen: reason='duplicate'
        else: seen.add(row['id']); valid.append(row); continue
        rejected.append({'index':i,'reason':reason})
    return {'valid':valid,'rejected':rejected}
"""
    elif family == DATA_FAMILIES[4]:
        title="Produce a ledger reconciliation JSON report"
        text="Read public input.json. Each ledger has account and signed amount_cents. Sum per account on both ledgers, missing means zero. Return a JSON object {'mismatches':[{'account','left_cents','right_cents','difference_cents'}]} sorted by account, only nonzero differences, left minus right. Submit the JSON result file."
        submission="json"
        cases=[{"left":[{"account":"a","amount_cents":r.randint(100,100000)},{"account":"a","amount_cents":30},{"account":"b","amount_cents":99},{"account":"d","amount_cents":5}],
                "right":[{"account":"a","amount_cents":50},{"account":"c","amount_cents":21},{"account":"d","amount_cents":5}]}]
        def oracle(p):
            keys=sorted({x["account"] for x in p["left"]+p["right"]});out=[]
            for key in keys:
                l=sum(x["amount_cents"] for x in p["left"] if x["account"]==key)
                rr=sum(x["amount_cents"] for x in p["right"] if x["account"]==key)
                if l!=rr: out.append({"account":key,"left_cents":l,"right_cents":rr,"difference_cents":l-rr})
            return {"mismatches":out}
        starter="""def solve(payload):
    return {'mismatches':[]}
"""
        reference="""def solve(payload):
    totals={}
    for side, name in enumerate(('left','right')):
        for row in payload[name]:
            vals=totals.setdefault(row['account'],[0,0]);vals[side]+=row['amount_cents']
    return {'mismatches':[{'account':key,'left_cents':l,'right_cents':r,'difference_cents':l-r}
        for key,(l,r) in sorted(totals.items()) if l!=r]}
"""
    else: raise ValueError("unknown data engineering family")
    return Blueprint(family,"data_engineering","etl_quality",title,text,3,
                     PythonMaterial(starter,reference,tuple(PythonCase(f"case_{i+1}",p,oracle(p),i==0 and submission=="python") for i,p in enumerate(cases)),submission=submission))
