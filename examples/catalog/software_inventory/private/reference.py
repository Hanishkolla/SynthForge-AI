def solve(payload):
    stock=dict(payload['stock']); accepted=[]
    for req in payload['requests']:
        needed={}
        for line in req['lines']:
            k=line['sku']; needed[k]=needed.get(k,0)+line['qty']
        if all(k in stock and stock[k]>=n for k,n in needed.items()):
            for k,n in needed.items(): stock[k]-=n
            accepted.append(req['id'])
    return {'accepted':accepted,'stock':stock}
