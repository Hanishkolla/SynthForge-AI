"""Cross-platform local launch helper; install dependencies explicitly first."""
from __future__ import annotations
import argparse
import importlib.util
import os
from pathlib import Path
import secrets
import subprocess
import sys


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset",type=Path,help="Extracted SynthForge_Research_v0.35 directory")
    parser.add_argument("--workspace",type=Path)
    parser.add_argument("--port",type=int,default=8765)
    parser.add_argument("--check",action="store_true",help="Check prerequisites without starting the dashboard")
    args=parser.parse_args(argv)
    root=Path(__file__).resolve().parent
    if sys.version_info<(3,11):
        print("Python 3.11 or 3.12 is required.",file=sys.stderr);return 2
    required=("synthforge","pydantic","fastapi","uvicorn")
    missing=[m for m in required if importlib.util.find_spec(m) is None]
    if missing:
        print("Missing: "+", ".join(missing),file=sys.stderr)
        print('Run: python -m pip install -e ".[web,parquet]"',file=sys.stderr);return 2
    dataset=args.dataset
    if dataset is None:
        for p in (root.parent/"SynthForge_Research_v0.35",root/"SynthForge_Research_v0.35"):
            if (p/"catalog").is_dir():
                dataset=p;break
    if not 1024<=args.port<=65535:parser.error("port must be 1024–65535")
    workspace=(args.workspace or root/"runs"/"dashboard").resolve()
    cmd=[sys.executable,"-m","synthforge","serve","--workspace",str(workspace),"--port",str(args.port)]
    if dataset is not None:
        dataset=dataset.resolve()
        if not (dataset/"catalog").is_dir():
            print("Dataset must contain catalog/; extract the research ZIP first.",file=sys.stderr);return 2
        cmd.extend(["--source",str(dataset/"catalog")])
        for flag,sub in (("--reports","reports"),("--prepared","prepared_training")):
            if (dataset/sub).is_dir():cmd.extend([flag,str(dataset/sub)])
        print("Dataset:",dataset)
    else:print("No extracted research dataset found. Starting an empty generation workspace.")
    print("Workspace:",workspace)
    if args.check:
        print("Prerequisite check passed. No server started.");return 0
    token=secrets.token_urlsafe(32)
    env=dict(os.environ,SYNTHFORGE_API_TOKEN=token)
    print("Dashboard: http://127.0.0.1:"+str(args.port))
    print("Local connection token:",token)
    print("Existing bundles are validated on startup. A full corpus can take a minute.",flush=True)
    try:return subprocess.run(cmd,cwd=root,env=env).returncode
    except KeyboardInterrupt:return 0


if __name__=="__main__":raise SystemExit(main())
