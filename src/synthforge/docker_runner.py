"""Opt-in Docker worker; no host fallback or oracle mounting."""
from __future__ import annotations
import json
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from .contracts import ResourceBudget

DEFAULT_IMAGE = "synthforge-worker:0.12"
MAX_RESPONSE = 2_000_000

@dataclass(frozen=True)
class Execution:
    status: str
    outputs: list[dict] | None = None
    cleanup_confirmed: bool | None = None

def docker_plan(image: str = DEFAULT_IMAGE, name: str = "sf-plan") -> list[str]:
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/:@-]{0,199}", image):
        raise ValueError("invalid local image reference")
    if not re.fullmatch(r"sf-[a-z0-9-]{1,64}", name):
        raise ValueError("invalid container name")
    return ["docker", "run", "--rm", "--name", name, "--pull=never",
            "--network", "none", "--read-only", "--user", "65532:65532",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--pids-limit", "64", "--memory", "128m", "--memory-swap", "128m",
            "--cpus", "0.5", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m",
            "--ipc", "private", "--ulimit", "nofile=64:64", "--init",
            "--stop-timeout", "1", "--log-driver", "none", "-i", image]

def preflight(image: str = DEFAULT_IMAGE) -> dict:
    docker_plan(image)
    if not shutil.which("docker"):
        return {"available": False, "reason": "docker CLI not installed"}
    try:
        for args, reason in [(["docker", "info"], "daemon unavailable"),
                             (["docker", "image", "inspect", image], "trusted local image missing")]:
            p = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if p.returncode:
                return {"available": False, "reason": reason}
        return {"available": True, "reason": "CLI, daemon and local image accessible"}
    except (OSError, subprocess.TimeoutExpired):
        return {"available": False, "reason": "docker preflight failed"}

def parse_outputs(raw: bytes, count: int) -> list[dict] | None:
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result
    def reject(_):
        raise ValueError("nonfinite")
    try:
        values = json.loads(raw, object_pairs_hook=unique, parse_constant=reject)
        # Reject overflowed floats such as 1e999 as well.
        json.dumps(values, allow_nan=False)
    except (ValueError, RecursionError, OverflowError):
        return None
    if not isinstance(values, list) or len(values) != count:
        return None
    if any(not isinstance(v, dict) or type(v.get("ok")) is not bool or
           set(v) != ({"ok", "value"} if v["ok"] else {"ok"}) for v in values):
        return None
    return values

def execute(source: str, inputs: list, budget: ResourceBudget, *, image: str = DEFAULT_IMAGE) -> Execution:
    if not source.strip() or len(source.encode()) > budget.max_input_bytes or not 1 <= len(inputs) <= 100:
        return Execution("invalid_candidate")
    payload = json.dumps({"source": source, "inputs": inputs}, allow_nan=False).encode()
    if len(payload) > 2_000_000:
        return Execution("invalid_candidate")
    if not preflight(image)["available"]:
        return Execution("docker_unavailable")
    name = "sf-" + uuid.uuid4().hex
    command = docker_plan(image, name)
    chunks = bytearray()
    overflow = threading.Event()
    status = "execution_failed"
    cleanup = False
    process = None
    with tempfile.TemporaryFile() as stdin:
        stdin.write(payload)
        stdin.seek(0)
        try:
            process = subprocess.Popen(command, stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            def drain():
                try:
                    while data := process.stdout.read1(65536):
                        if len(chunks) + len(data) > MAX_RESPONSE:
                            overflow.set()
                            process.kill()
                            return
                        chunks.extend(data)
                except OSError:
                    pass
            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            try:
                process.wait(timeout=budget.wall_time_ms / 1000)
                reader.join(timeout=1)
                status = ("output_limit" if overflow.is_set() else
                          "execution_failed" if process.returncode or reader.is_alive() else "completed")
            except subprocess.TimeoutExpired:
                status = "timeout"
        except OSError:
            status = "execution_failed"
        finally:
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            # The CLI may die before the container. Explicit force-delete and check.
            try:
                subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=5)
                check = subprocess.run(["docker", "container", "ls", "-a", "-q", "--filter", "name=^/" + name + "$"],
                                       capture_output=True, timeout=5)
                cleanup = check.returncode == 0 and not check.stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                pass
            if process is not None:
                process.stdout.close()
    if not cleanup:
        return Execution("cleanup_unconfirmed", cleanup_confirmed=False)
    if status != "completed":
        return Execution(status, cleanup_confirmed=True)
    values = parse_outputs(bytes(chunks), len(inputs))
    return Execution("completed" if values is not None else "invalid_output", values, True)

def score_isolated(bundle: Path, source: str, *, image: str = DEFAULT_IMAGE):
    from .catalog_validation import load_catalog
    from .mutation import resolve_record
    from .materials import PythonMaterial
    from .general_scoring import outcome, strict_json_equal
    task, private = load_catalog(bundle)
    m = resolve_record(task.family, private.generation).blueprint.evaluator
    if not isinstance(m, PythonMaterial) or m.submission != "python":
        raise ValueError("not a Python repair task")
    execution = execute(source, [c.input for c in m.cases], task.resource_budget, image=image)
    if execution.outputs is None:
        return None, execution.status
    passed = sum(o["ok"] and strict_json_equal(o["value"], c.expected)
                 for o, c in zip(execution.outputs, m.cases))
    return outcome(passed, len(m.cases), "one or more executable cases failed"), execution.status
