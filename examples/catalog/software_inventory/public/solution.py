def solve(payload):
    stock=dict(payload['stock']); accepted=[]
    for req in payload['requests']:
        ok=True
        for line in req['lines']:
            sku=line['sku']; n=line['qty']
            if stock.get(sku,0)<n: ok=False; break
            stock[sku]-=n
        if ok: accepted.append(req['id'])
    return {'accepted':accepted,'stock':stock}
