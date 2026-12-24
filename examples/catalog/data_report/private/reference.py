def solve(payload):
    totals={}
    for side, name in enumerate(('left','right')):
        for row in payload[name]:
            vals=totals.setdefault(row['account'],[0,0]);vals[side]+=row['amount_cents']
    return {'mismatches':[{'account':key,'left_cents':l,'right_cents':r,'difference_cents':l-r}
        for key,(l,r) in sorted(totals.items()) if l!=r]}
