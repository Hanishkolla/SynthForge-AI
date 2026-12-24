"""Function-level repository repair tasks; expected results computed independently."""
from __future__ import annotations
from decimal import Decimal, ROUND_HALF_UP
from collections import Counter
import random
from .materials import Blueprint, PythonCase, PythonMaterial

SOFTWARE_FAMILIES = (
    "software.discount_rounding", "software.pagination", "software.inventory_reservation",
    "software.api_response", "software.event_idempotency",
)

def software_blueprint(family: str, seed: int) -> Blueprint:
    r=random.Random(seed)
    if family == SOFTWARE_FAMILIES[0]:
        title="Repair invoice discount calculation"
        text="Implement solve(payload) in solution.py. payload has items with unit_cents and quantity, and discount_bps (0–10000). Compute subtotal; apply discount once using round-half-up to integer cents. Return subtotal_cents, discount_cents, total_cents."
        cases=[{"items":[{"unit_cents":r.randint(200,20000),"quantity":2}],"discount_bps":0},
               {"items":[{"unit_cents":1,"quantity":1}],"discount_bps":5000},
               {"items":[{"unit_cents":r.randint(10,999),"quantity":3},{"unit_cents":5,"quantity":2}],"discount_bps":1250},
               {"items":[],"discount_bps":10000},{"items":[{"unit_cents":99,"quantity":4}],"discount_bps":10000}]
        def oracle(p):
            subtotal=sum(x["unit_cents"]*x["quantity"] for x in p["items"])
            discount=int((Decimal(subtotal)*Decimal(p["discount_bps"])/10000).quantize(Decimal(1),rounding=ROUND_HALF_UP))
            return {"subtotal_cents":subtotal,"discount_cents":discount,"total_cents":subtotal-discount}
        starter="""def solve(payload):
    subtotal=sum(x['unit_cents']*x['quantity'] for x in payload['items'])
    discount=round(subtotal*payload['discount_bps']/10000)
    return {'subtotal_cents':subtotal,'discount_cents':discount,'total_cents':subtotal-discount}
"""
        reference=starter.replace("round(subtotal*payload['discount_bps']/10000)","(subtotal*payload['discount_bps']+5000)//10000")
    elif family == SOFTWARE_FAMILIES[1]:
        title="Fix paginated service results"
        text="solve(payload) receives items (list), page >=1 and page_size >=1. Preserve input order, return {'items': page slice, 'total_pages': ceil(n/page_size)}. Empty or past-end page yields empty list."
        cases=[{"items":[r.randint(1,100000) for _ in range(4)],"page":1,"page_size":2},
               {"items":[10,20,30,40,50],"page":2,"page_size":2},
               {"items":list(range(r.randint(6,12))),"page":3,"page_size":3},
               {"items":[],"page":1,"page_size":5},{"items":[1],"page":10,"page_size":2}]
        def oracle(p):
            pages=[p["items"][i:i+p["page_size"]] for i in range(0,len(p["items"]),p["page_size"])]
            return {"items":pages[p["page"]-1] if p["page"]<=len(pages) else [],"total_pages":len(pages)}
        starter="""def solve(payload):
    items=payload['items']; size=payload['page_size']; page=payload['page']
    return {'items':items[page*size:(page+1)*size], 'total_pages':len(items)//size}
"""
        reference="""def solve(payload):
    items=payload['items']; size=payload['page_size']; page=payload['page']
    start=(page-1)*size
    return {'items':items[start:start+size], 'total_pages':(len(items)+size-1)//size}
"""
    elif family == SOFTWARE_FAMILIES[2]:
        title="Make inventory reservations atomic"
        text="solve(payload) receives stock {sku: quantity} and requests in order (each id and lines {sku,qty}). Combine repeated SKUs per request. Accept only when every SKU exists and has enough available stock; rejected request must leave all stock unchanged. Return accepted IDs in input order and remaining stock."
        cases=[{"stock":{"a":r.randint(10,10000)},"requests":[{"id":"1","lines":[{"sku":"a","qty":2}]}]},
               {"stock":{"a":4,"b":1},"requests":[{"id":"x","lines":[{"sku":"a","qty":2},{"sku":"b","qty":2}]}]},
               {"stock":{"a":3},"requests":[{"id":"r","lines":[{"sku":"a","qty":2},{"sku":"a","qty":2}]}]},
               {"stock":{"a":r.randint(5,10)},"requests":[{"id":"bad","lines":[{"sku":"z","qty":1}]},{"id":"good","lines":[{"sku":"a","qty":3}]}]},
               {"stock":{"a":2},"requests":[{"id":"1","lines":[{"sku":"a","qty":2}]},{"id":"2","lines":[{"sku":"a","qty":1}]}]}]
        def oracle(p):
            stock=dict(p["stock"]); accepted=[]
            for request in p["requests"]:
                demand=Counter()
                for line in request["lines"]: demand[line["sku"]]+=line["qty"]
                updated={k:v-demand[k] for k,v in stock.items()}
                if set(demand)<=set(stock) and min(updated.values(),default=0)>=0:
                    stock=updated;accepted.append(request["id"])
            return {"accepted":accepted,"stock":stock}
        starter="""def solve(payload):
    stock=dict(payload['stock']); accepted=[]
    for req in payload['requests']:
        ok=True
        for line in req['lines']:
            sku=line['sku']; n=line['qty']
            if stock.get(sku,0)<n: ok=False; break
            stock[sku]-=n
        if ok: accepted.append(req['id'])
    return {'accepted':accepted,'stock':stock}
"""
        reference="""def solve(payload):
    stock=dict(payload['stock']); accepted=[]
    for req in payload['requests']:
        needed={}
        for line in req['lines']:
            k=line['sku']; needed[k]=needed.get(k,0)+line['qty']
        if all(k in stock and stock[k]>=n for k,n in needed.items()):
            for k,n in needed.items(): stock[k]-=n
            accepted.append(req['id'])
    return {'accepted':accepted,'stock':stock}
"""
    elif family == SOFTWARE_FAMILIES[3]:
        title="Repair request validation and API response contract"
        text="Implement pure handler solve(payload) with method and body object. Non-POST must return {status:405,body:{error:'method'}}. For POST, name must be nonblank string after strip, quantity must be positive integer (not boolean). Invalid body returns status 400 error 'invalid'; valid returns 201 body with trimmed name and quantity. No network server required."
        cases=[{"method":"POST","body":{"name":f" Widget {r.randint(100,999999)} ","quantity":2}},
               {"method":"GET","body":{"name":"x","quantity":1}},
               {"method":"POST","body":{"name":"  ","quantity":5}},
               {"method":"POST","body":{"name":"x","quantity":True}},
               {"method":"POST","body":{"name":"new","quantity":r.randint(1,20)}},
               {"method":"POST","body":{"quantity":-1}}]
        def oracle(p):
            if p["method"]!="POST": return {"status":405,"body":{"error":"method"}}
            n=p["body"].get("name");q=p["body"].get("quantity")
            if type(n) is str and n.strip() and type(q) is int and q>0:
                return {"status":201,"body":{"name":n.strip(),"quantity":q}}
            return {"status":400,"body":{"error":"invalid"}}
        starter="""def solve(payload):
    b=payload['body']; n=b.get('name'); q=b.get('quantity')
    if not n or not isinstance(q,int) or q<=0:
        return {'status':400,'body':{'error':'invalid'}}
    return {'status':201,'body':{'name':n,'quantity':q}}
"""
        reference="""def solve(payload):
    if payload['method']!='POST': return {'status':405,'body':{'error':'method'}}
    b=payload['body']; n=b.get('name'); q=b.get('quantity')
    if type(n) is not str or not n.strip() or type(q) is not int or q<=0:
        return {'status':400,'body':{'error':'invalid'}}
    return {'status':201,'body':{'name':n.strip(),'quantity':q}}
"""
    elif family == SOFTWARE_FAMILIES[4]:
        title="Fix duplicate-event idempotency"
        text="solve(payload) receives events with id, account and signed delta_cents. Process only first occurrence of every id globally, ignoring subsequent duplicates even if account or data differs. Return {'balances': account totals, 'processed': count of unique event IDs}."
        cases=[{"events":[{"id":"a","account":"x","delta_cents":r.randint(1,100000)}]},
               {"events":[{"id":"a","account":"x","delta_cents":4},{"id":"a","account":"y","delta_cents":9}]},
               {"events":[{"id":str(i%3),"account":"x","delta_cents":r.randint(-99,99)} for i in range(8)]},
               {"events":[]},{"events":[{"id":"1","account":"a","delta_cents":-9},{"id":"2","account":"a","delta_cents":9}]}]
        def oracle(p):
            first={}
            for e in reversed(p["events"]): first[e["id"]]=e
            accounts={e["account"] for e in first.values()}
            return {"balances":{a:sum(e["delta_cents"] for e in first.values() if e["account"]==a) for a in accounts},"processed":len(first)}
        starter="""def solve(payload):
    balances={}
    for e in payload['events']:
        k=e['account']; balances[k]=balances.get(k,0)+e['delta_cents']
    return {'balances':balances,'processed':len(payload['events'])}
"""
        reference="""def solve(payload):
    seen=set(); balances={}
    for e in payload['events']:
        if e['id'] in seen: continue
        seen.add(e['id']); k=e['account']; balances[k]=balances.get(k,0)+e['delta_cents']
    return {'balances':balances,'processed':len(seen)}
"""
    else: raise ValueError("unknown software family")
    return Blueprint(family,"software_engineering","python_repair",title,text,2,
                     PythonMaterial(starter,reference,tuple(PythonCase(f"case_{i+1}",p,oracle(p),i==0) for i,p in enumerate(cases))))
