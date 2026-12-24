"""Executable comparison policies and trusted local candidate evaluation.

The Python runner is NOT a security sandbox. Only generated reference/fixture code
or explicitly trusted researcher-authored candidates may run here.
"""
from __future__ import annotations
import json
import math
import hashlib
import os
import signal
import threading
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .contracts import ResourceBudget, safe_relative_path
from .materials import PythonMaterial, SqlMaterial
from .scoring import QueryRejected, run_query
from .json_utils import strict_loads

@dataclass(frozen=True)
class DetailedScore:
    passed: bool
    score: float
    points: int
    max_points: int
    reason: str
    cases_passed: int
    cases_total: int

    def as_dict(self) -> dict:
        return asdict(self)

def outcome(passed_count: int, total: int, reason: str) -> DetailedScore:
    if total <= 0 or not 0 <= passed_count <= total:
        raise ValueError("invalid scoring counts")
    return DetailedScore(passed_count==total,passed_count/total,passed_count,total,
                         "correct" if passed_count==total else reason,passed_count,total)

def strict_json_equal(actual: Any, expected: Any, *, tolerance: float=0.0) -> bool:
    """Recursive exact schema/type/value match; tolerance only for float expectations."""
    if type(expected) is float:
        try:
            return (type(actual) in (float,int) and math.isfinite(actual) and
                    math.isfinite(expected) and math.isclose(actual,expected,rel_tol=tolerance,abs_tol=tolerance))
        except (OverflowError, TypeError):
            return False
    if type(actual) is not type(expected): return False
    if isinstance(expected,dict):
        return actual.keys()==expected.keys() and all(strict_json_equal(actual[k],v,tolerance=tolerance) for k,v in expected.items())
    if isinstance(expected,list):
        return len(actual)==len(expected) and all(strict_json_equal(a,b,tolerance=tolerance) for a,b in zip(actual,expected))
    return actual==expected

def compare_file_state(root: Path, expected: dict[str,str]) -> bool:
    """Compare a bounded, exact output tree against SHA-256 manifest; no link traversal."""
    if not root.is_dir() or root.is_symlink(): return False
    try:
        for name,digest in expected.items():
            safe_relative_path(name)
            if len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest): return False
        seen={}
        for path in root.rglob("*"):
            if path.is_symlink(): return False
            if path.is_dir(): continue
            if not path.is_file() or path.stat().st_nlink>1 or path.stat().st_size>1_000_000: return False
            rel=path.relative_to(root).as_posix();safe_relative_path(rel)
            seen[rel]=hashlib.sha256(path.read_bytes()).hexdigest()
            if len(seen)>1000:return False
        return seen==expected
    except (OSError,ValueError): return False

def score_general_sql(db: Path, sql: str, material: SqlMaterial, budget: ResourceBudget) -> DetailedScore:
    allowed={t.name:{n for n,_ in t.columns}|{""} for t in material.tables}
    try: result=run_query(db,sql,budget=budget,allowed_columns=allowed)
    except QueryRejected: return outcome(0,1,"query rejected")
    if result.columns!=tuple(n for n,_ in material.columns): return outcome(0,1,"incorrect columns")
    if len(result.rows)!=len(material.rows): return outcome(0,1,"incorrect row count")
    for a,e in zip(result.rows,material.rows):
        if len(a)!=len(e):return outcome(0,1,"incorrect row width")
        for got,want,(_,typ) in zip(a,e,material.columns):
            if typ=="number":
                try:
                    correct=type(got) in (float,int) and math.isfinite(got) and math.isclose(got,want,rel_tol=1e-9,abs_tol=1e-9)
                except (TypeError,OverflowError): correct=False
            else: correct=type(got) is type(want) and got==want
            if not correct:return outcome(0,1,"incorrect row values or types")
    return outcome(1,1,"correct")

_WORKER = r'''
import contextlib, json, sys
from pathlib import Path
try:
    inputs=json.loads(sys.stdin.read())
    ns={"__name__":"candidate","__file__":"solution.py"}
    with contextlib.redirect_stdout(sys.stderr):
        exec(compile(Path("solution.py").read_text(encoding="utf-8"),"solution.py","exec"),ns)
    fn=ns["solve"]
    if not callable(fn): raise TypeError()
    results=[]
    for value in inputs:
        try:
            with contextlib.redirect_stdout(sys.stderr): result=fn(value)
            json.dumps(result,allow_nan=False)
            results.append({"ok":True,"value":result})
        except Exception:
            results.append({"ok":False})
    print(json.dumps(results,allow_nan=False))
except Exception:
    sys.exit(2)
'''

def python_outputs(source: str, inputs: list, budget: ResourceBudget, *, trusted: bool) -> list[dict] | None:
    """Bound subprocess output and time. Still trusted-only, not a sandbox."""
    if not trusted:raise ValueError("trusted Python execution requires explicit authorization")
    try:
        if not source.strip() or len(source.encode("utf-8"))>budget.max_input_bytes or not 1<=len(inputs)<=100:return None
        payload=json.dumps(inputs,allow_nan=False).encode("utf-8")
    except (ValueError,TypeError,RecursionError):return None
    if len(payload)>2_000_000:return None
    with tempfile.TemporaryDirectory(prefix="synthforge-trusted-") as d:
        root=Path(d)
        (root/"solution.py").write_text(source,encoding="utf-8")
        (root/"worker.py").write_text(_WORKER,encoding="utf-8")
        with tempfile.TemporaryFile() as stdin:
            stdin.write(payload);stdin.seek(0)
            try:
                process=subprocess.Popen([sys.executable,"-I","-B","-S","worker.py"],stdin=stdin,
                    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,cwd=root,
                    start_new_session=(os.name=="posix"))
            except OSError:return None
            chunks=bytearray();overflow=threading.Event();failed=threading.Event()
            def stop():
                try:
                    if os.name=="posix":os.killpg(process.pid,signal.SIGKILL)
                    elif process.poll() is None:process.kill()
                except (OSError,ProcessLookupError):pass
            def drain():
                try:
                    while True:
                        data=process.stdout.read1(65536)
                        if not data:break
                        if len(chunks)+len(data)>2_000_000:
                            overflow.set();stop();break
                        chunks.extend(data)
                except (OSError,ValueError):failed.set()
            reader=threading.Thread(target=drain,daemon=True);reader.start()
            try:
                process.wait(timeout=budget.wall_time_ms/1000)
                reader.join(timeout=.25)
                pipe_stalled=reader.is_alive()
                if pipe_stalled:stop();reader.join(timeout=.25)
                # Do not accept output after a worker/descendant held its pipe open.
                if pipe_stalled or reader.is_alive() or overflow.is_set() or failed.is_set() or process.returncode:return None
                result=strict_loads(bytes(chunks))
            except (subprocess.TimeoutExpired,ValueError,RecursionError):
                stop();return None
            finally:
                if process.poll() is None:
                    stop()
                    try:process.wait(timeout=1)
                    except subprocess.TimeoutExpired:pass
                reader.join(timeout=.25)
                if not reader.is_alive():process.stdout.close()
    if not isinstance(result,list) or len(result)!=len(inputs):return None
    if any(not isinstance(x,dict) or type(x.get("ok")) is not bool or
           (x["ok"] and set(x)!={"ok","value"}) or
           (not x["ok"] and set(x)!={"ok"}) for x in result):return None
    return result


def score_python(source: str, material: PythonMaterial, budget: ResourceBudget, *, trusted: bool) -> DetailedScore:
    outputs=python_outputs(source,[c.input for c in material.cases],budget,trusted=trusted)
    if outputs is None:return outcome(0,len(material.cases),"execution failed or timed out")
    passed=sum(bool(o["ok"] and strict_json_equal(o["value"],c.expected)) for o,c in zip(outputs,material.cases))
    return outcome(passed,len(material.cases),"one or more executable cases failed")

def score_json(candidate: Any, material: PythonMaterial) -> DetailedScore:
    if material.submission!="json" or len(material.cases)!=1:raise ValueError("not a JSON report task")
    return outcome(int(strict_json_equal(candidate,material.cases[0].expected)),1,"incorrect structured output")
