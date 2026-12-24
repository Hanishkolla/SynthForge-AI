"""Command-line interface for the offline milestone 1 pilot."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .generator import generate
from .pilot import run_pilot
from .schema import GenerationConfig, PrivateEvaluator, PublicTask
from .scoring import score_sql
from .validation import load_bundle, validate


def emit(value: dict) -> None:
    print(json.dumps(value, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="synthforge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate a new deterministic task bundle")
    gen.add_argument("--seed", type=int, required=True)
    gen.add_argument("--month", default="2025-01")
    gen.add_argument("--random-orders", type=int, default=24)
    gen.add_argument("--output", type=Path, required=True)
    val = sub.add_parser("validate", help="validate a complete privileged task bundle")
    val.add_argument("bundle", type=Path)
    score = sub.add_parser("score", help="validate bundle and score a locally authored SQL file")
    score.add_argument("bundle", type=Path)
    score.add_argument("--sql-file", type=Path, required=True)
    schema = sub.add_parser("schema", help="emit the public or private JSON schema")
    schema.add_argument("visibility", choices=["public", "private"])
    pilot = sub.add_parser("pilot", help="run seeded positive/negative controls")
    pilot.add_argument("--output", type=Path, required=True)
    pilot.add_argument("--count", type=int, default=12)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            config = GenerationConfig(
                seed=args.seed, month=args.month, random_orders=args.random_orders,
            )
            task = generate(config, args.output)
            emit({"task_id": task.task_id, "bundle": str(args.output),
                  "public": str(args.output / "public")})
            return 0
        if args.command == "validate":
            report = validate(args.bundle)
            emit(report.as_dict())
            return 0 if report.accepted else 1
        if args.command == "score":
            report = validate(args.bundle)
            if not report.accepted:
                emit({"passed": False, "reason": "bundle failed validation"})
                return 1
            task, evaluator = load_bundle(args.bundle)
            if not args.sql_file.is_file() or args.sql_file.stat().st_size > 16_384:
                raise ValueError("candidate SQL file missing or too large")
            result = score_sql(args.bundle / "public/database.sqlite",
                               args.sql_file.read_text(encoding="utf-8"), task, evaluator)
            emit(asdict(result))
            return 0 if result.passed else 1
        if args.command == "schema":
            emit((PublicTask if args.visibility == "public" else PrivateEvaluator).model_json_schema())
            return 0
        if args.command == "pilot":
            report_dict = run_pilot(args.output, args.count)
            emit({k: v for k, v in report_dict.items() if k != "runs"})
            return 0 if report_dict["all_expected"] else 1
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2
