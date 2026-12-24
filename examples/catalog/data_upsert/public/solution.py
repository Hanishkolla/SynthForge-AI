def solve(payload):
    state={r['key']:r for r in payload['existing']}
    for r in payload['incoming']:
        if r['deleted']: state.pop(r['key'],None)
        else: state[r['key']]=r
    return [state[k] for k in sorted(state)]
