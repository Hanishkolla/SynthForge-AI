def solve(payload):
    state={}
    for row in payload['existing']+payload['incoming']:
        key=row['key']
        if key not in state or row['version']>state[key]['version']:
            state[key]=row
    return [state[k] for k in sorted(state) if not state[k]['deleted']]
