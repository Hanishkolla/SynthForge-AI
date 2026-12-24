"""Synthetic text/CSV document workflows; independent generated ground truths."""
from __future__ import annotations
import random
from collections import defaultdict
from .materials import Blueprint,PythonCase,PythonMaterial

DOCUMENT_FAMILIES=("document.invoice_extract","document.table_normalization","document.purchase_reconciliation",
                   "document.classification","document.policy_version")

def document_blueprint(family:str,seed:int)->Blueprint:
    r=random.Random(seed)
    if family==DOCUMENT_FAMILIES[0]:
        title="Extract invoice totals from inconsistent layouts"
        instructions=("Read each document whose text begins INVOICE. Ignore NOTE documents. Two invoice layouts use newline "
            "or semicolon separators and key=value fields. Items use qty*unit_cents. Calculate total_cents from items, "
            "compare to declared_cents, report signed difference (calculated minus declared). Return {'invoices':"
            "[{'doc_id','invoice_id','total_cents','declared_cents','difference_cents'}]} sorted by doc_id.")
        docs=[];rows=[]
        for i in range(4):
            doc_id=f"INV-{i+1}";ident=f"SYN-{seed}-{i+1}"
            items=[(r.randint(1,5),r.randint(100,5000)) for _ in range(3)]
            total=sum(q*c for q,c in items);declared=total+(0 if i%2==0 else r.randint(1,99))
            sep="\n" if i%2==0 else ";"
            text=sep.join(["INVOICE","id="+ident,*[f"item={q}*{c}" for q,c in items],f"declared_cents={declared}"])
            docs.append({"doc_id":doc_id,"text":text})
            rows.append({"doc_id":doc_id,"invoice_id":ident,"total_cents":total,"declared_cents":declared,"difference_cents":total-declared})
        docs.append({"doc_id":"NOTE-1","text":"NOTE\nSynthetic routing cover sheet. Not an invoice."})
        expected={"invoices":rows}
        reference="""def solve(payload):
    output=[]
    for d in sorted(payload['documents'],key=lambda d:d['doc_id']):
        if not d['text'].startswith('INVOICE'):continue
        fields=d['text'].replace(';','\\n').splitlines()[1:]
        total=0
        for line in fields:
            k,v=line.split('=',1)
            if k=='id':ident=v
            elif k=='declared_cents':declared=int(v)
            elif k=='item':
                q,c=map(int,v.split('*'));total+=q*c
        output.append(dict(doc_id=d['doc_id'],invoice_id=ident,total_cents=total,declared_cents=declared,difference_cents=total-declared))
    return {'invoices':output}
"""
        difficulty=3
    elif family==DOCUMENT_FAMILIES[1]:
        title="Normalize mixed document tables"
        instructions=("Documents contain either comma-separated columns sku,qty,unit_cents or pipe-separated columns "
            "product|units|unit_cost_cents. Ignore NOTE. All numeric fields are nonnegative integer values. Aggregate "
            "quantity and line total (quantity times unit cents) across all rows for each SKU. Return "
            "{'items':[{'sku','quantity','total_cents'}]} sorted by sku. Do not multiply aggregate quantity by one arbitrary price.")
        docs=[];totals=defaultdict(lambda:[0,0])
        for i in range(2):
            sep="," if i==0 else "|";head="sku,qty,unit_cents" if i==0 else "product|units|unit_cost_cents"
            lines=[head]
            for sku in ("A","B","A","C"):
                n=r.randint(1,9);c=r.randint(25,999);lines.append(sep.join((sku,str(n),str(c))))
                totals[sku][0]+=n;totals[sku][1]+=n*c
            docs.append({"doc_id":f"TABLE-{i+1}","text":"\n".join(lines)})
        expected={"items":[{"sku":sku,"quantity":vals[0],"total_cents":vals[1]} for sku,vals in sorted(totals.items())]}
        reference="""def solve(payload):
    import csv
    grouped={}
    for d in payload['documents']:
        lines=d['text'].splitlines()
        if lines[0].startswith('NOTE'):continue
        sep='|' if '|' in lines[0] else ','
        data=csv.reader(lines,delimiter=sep);next(data)
        for key,q,c in data:
            grouped.setdefault(key,[]).append((int(q),int(c)))
    return {'items':[dict(sku=k,quantity=sum(n for n,_ in vs),total_cents=sum(n*c for n,c in vs)) for k,vs in sorted(grouped.items())]}
"""
        difficulty=3
    elif family==DOCUMENT_FAMILIES[2]:
        title="Reconcile purchase orders and delivery documents"
        instructions=("Read PO or RECEIPT documents. First line is 'PO <order_id>' or 'RECEIPT <order_id>', subsequent lines "
            "are SKU:quantity. Ignore NOTE documents. Sum ordered and received quantities for each (order_id,SKU), "
            "including missing counterparts as zero. Return {'exceptions':[{'order_id','sku','ordered','received','difference'}]} "
            "where difference is ordered minus received and nonzero. Sort by order_id then sku.")
        docs=[];ordered={};received={}
        for j in range(2):
            oid=f"PO-{seed}-{j}"
            a=r.randint(5,20);b=r.randint(2,12)
            ordered[(oid,"X")]=a;ordered[(oid,"Y")]=b
            docs.append({"doc_id":f"PO-{j}","text":f"PO {oid}\nX:{a}\nY:{b}"})
            first=a-1;second=1 if j==0 else 2
            received[(oid,"X")]=first+second
            docs.append({"doc_id":f"GR-{j}-a","text":f"RECEIPT {oid}\nX:{first}"})
            docs.append({"doc_id":f"GR-{j}-b","text":f"RECEIPT {oid}\nX:{second}\nY:{b-1}"})
            received[(oid,"Y")]=b-1
        # receipt-only SKU exercises missing PO item.
        received[(f"PO-{seed}-0","Z")]=2
        docs.append({"doc_id":"GR-extra","text":f"RECEIPT PO-{seed}-0\nZ:2"})
        expected={"exceptions":[dict(order_id=k[0],sku=k[1],ordered=ordered.get(k,0),received=received.get(k,0),
                    difference=ordered.get(k,0)-received.get(k,0)) for k in sorted(set(ordered)|set(received))
                    if ordered.get(k,0)!=received.get(k,0)]}
        reference="""def solve(payload):
    from collections import Counter
    sums={'PO':Counter(),'RECEIPT':Counter()}
    for d in payload['documents']:
        header,*lines=d['text'].splitlines()
        if header.startswith('NOTE'):continue
        kind,oid=header.split()
        for line in lines:
            sku,n=line.split(':')
            sums[kind][oid,sku]+=int(n)
    out=[]
    for oid,sku in sorted(sums['PO'].keys()|sums['RECEIPT'].keys()):
        a=sums['PO'][oid,sku];b=sums['RECEIPT'][oid,sku]
        if a!=b:out.append(dict(order_id=oid,sku=sku,ordered=a,received=b,difference=a-b))
    return {'exceptions':out}
"""
        difficulty=4
    elif family==DOCUMENT_FAMILIES[3]:
        title="Classify synthetic business documents"
        instructions=("Classify each document using the first line only, case-insensitively: contains INVOICE -> invoice; "
            "otherwise contains PURCHASE ORDER -> purchase_order; otherwise contains INCIDENT -> incident; otherwise other. "
            "Return {'labels':[{'doc_id','label'}]} sorted by doc_id. Body content must not override the heading.")
        templates=[("Invoice summary","invoice"),("PURCHASE ORDER / invoice reference","invoice"),
                   ("Purchase order confirmation","purchase_order"),("Incident ticket","incident"),
                   ("Conference note","other")]
        docs=[];rows=[]
        for i,(heading,label) in enumerate(templates):
            did=f"D-{i}"
            docs.append({"doc_id":did,"text":f"{heading}\nSynthetic record {seed}-{r.randrange(10000)}; invoice, incident, purchase order."})
            rows.append({"doc_id":did,"label":label})
        expected={"labels":rows}
        reference="""def solve(payload):
    output=[]
    for d in sorted(payload['documents'],key=lambda x:x['doc_id']):
        h=d['text'].splitlines()[0].upper()
        label='other'
        for word,target in [('INVOICE','invoice'),('PURCHASE ORDER','purchase_order'),('INCIDENT','incident')]:
            if word in h:
                label=target;break
        output.append({'doc_id':d['doc_id'],'label':label})
    return {'labels':output}
"""
        difficulty=2
    else:
        if family!=DOCUMENT_FAMILIES[4]:raise ValueError("unknown document family")
        title="Resolve conflicting approved policy revisions"
        instructions=("Each POLICY document contains key=value lines: policy, version (integer), status and limit_cents. "
            "Ignore NOTE and any status other than approved. For each policy select highest approved version, then "
            "lexicographically greatest doc_id on ties. Return {'policies':[{'policy','version','doc_id','limit_cents'}]} sorted by policy.")
        docs=[];rows=[]
        for policy in ("travel","equipment"):
            values=[r.randint(1000,50000) for _ in range(4)]
            configs=[(1,"approved",values[0]),(2,"approved",values[1]),(2,"approved",values[2]),(3,"draft",values[3])]
            for i,(version,status,limit) in enumerate(configs):
                docs.append({"doc_id":f"{policy}-{i}","text":f"POLICY\npolicy={policy}\nversion={version}\nstatus={status}\nlimit_cents={limit}"})
            rows.append({"policy":policy,"version":2,"doc_id":f"{policy}-2","limit_cents":values[2]})
        expected={"policies":sorted(rows,key=lambda x:x["policy"])}
        reference="""def solve(payload):
    approved={}
    for d in payload['documents']:
        if not d['text'].startswith('POLICY'):continue
        fields=dict(line.split('=',1) for line in d['text'].splitlines()[1:])
        if fields['status']!='approved':continue
        k=fields['policy'];v=int(fields['version'])
        row=dict(policy=k,version=v,doc_id=d['doc_id'],limit_cents=int(fields['limit_cents']))
        if k not in approved or (v,d['doc_id'])>(approved[k]['version'],approved[k]['doc_id']):approved[k]=row
    return {'policies':[approved[k] for k in sorted(approved)]}
"""
        difficulty=3
    r.shuffle(docs)
    return Blueprint(family,"document_intelligence","synthetic_document_processing",title,instructions,difficulty,
                     PythonMaterial("def solve(payload):\n    return {}\n",reference,
                                    (PythonCase("document_report",{"documents":docs},expected),),submission="json"))
