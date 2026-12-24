"""Container-side worker: receives input cases only, not expected outputs."""
import contextlib
import json
import sys

try:
    payload = json.loads(sys.stdin.buffer.read(2_000_001))
    ns = {"__name__": "candidate"}
    with contextlib.redirect_stdout(sys.stderr):
        exec(compile(payload["source"], "solution.py", "exec"), ns)
    solve = ns["solve"]
    results = []
    for case in payload["inputs"]:
        try:
            with contextlib.redirect_stdout(sys.stderr):
                value = solve(case)
            json.dumps(value, allow_nan=False)
            results.append({"ok": True, "value": value})
        except Exception:
            results.append({"ok": False})
    print(json.dumps(results, allow_nan=False))
except Exception:
    sys.exit(2)
