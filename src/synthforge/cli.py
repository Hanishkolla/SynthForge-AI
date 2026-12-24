"""Offline command-line interface for both supported pilot task schema versions."""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from .compatibility import run_compatibility
from .contracts import (
    DatasetManifest, PilotConfiguration, PrivateEvaluatorV2, PublicTaskV2,
    ValidationReceipt, default_pilot_config,
)
from .generator import generate
from .pilot import run_pilot
from .schema import GenerationConfig, PrivateEvaluator, PublicTask
from .scoring import score_sql
from .validation import Check, ValidationReport, load_bundle, validate
from .v2_bundle import (
    bundle_version, generate_v2, load_v2, migrate_v1, model_json, score_v2, validate_v2,
)


def emit(value: dict) -> None:
    print(json.dumps(value, indent=2))


def validate_any(bundle: Path) -> ValidationReport | ValidationReceipt:
    try:
        version = bundle_version(bundle)
    except (OSError, ValueError, RecursionError):
        return ValidationReport(None, (Check("version_dispatch", False,
            "invalid bundle layout or missing, unsupported, mismatched, or malformed schema version"),))
    return validate_v2(bundle) if version == "0.2" else validate(bundle)


def write_report(path: Path, bundle: Path, report: dict) -> None:
    if path.resolve().is_relative_to(bundle.resolve()):
        raise ValueError("validation report must be outside the task bundle")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="synthforge", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate a deterministic task bundle (default v0.2)")
    gen.add_argument("--seed", type=int)
    gen.add_argument("--month")
    gen.add_argument("--random-orders", type=int)
    gen.add_argument("--schema-version", choices=["0.1", "0.2"])
    gen.add_argument("--config", type=Path, help="strict v0.2 pilot configuration JSON")
    gen.add_argument("--output", type=Path, required=True)
    val = sub.add_parser("validate", help="validate an existing v0.1 or v0.2 pilot bundle")
    val.add_argument("bundle", type=Path)
    val.add_argument("--report", type=Path, help="save a new researcher-only validation report")
    score = sub.add_parser("score", help="validate bundle and score a locally authored SQL file")
    score.add_argument("bundle", type=Path)
    score.add_argument("--sql-file", type=Path, required=True)
    schema = sub.add_parser("schema", help="export a JSON Schema (default v0.2)")
    schema.add_argument("visibility", choices=["public", "private", "receipt", "config", "dataset"])
    schema.add_argument("--schema-version", choices=["0.1", "0.2"], default="0.2")
    pilot = sub.add_parser("pilot", help="run seeded positive/negative controls")
    pilot.add_argument("--output", type=Path, required=True)
    pilot.add_argument("--count", type=int, default=12)
    pilot.add_argument("--schema-version", choices=["0.1", "0.2"], default="0.2")
    migrate = sub.add_parser("migrate", help="validate and copy a v0.1 bundle as v0.2")
    migrate.add_argument("source", type=Path)
    migrate.add_argument("--output", type=Path, required=True)
    compatibility = sub.add_parser("compatibility", help="run migration and score parity experiment")
    compatibility.add_argument("--output", type=Path, required=True)
    compatibility.add_argument("--count", type=int, default=24)
    manifest = sub.add_parser("validate-manifest", help="check dataset manifest split invariants")
    manifest.add_argument("manifest", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "generate":
            if args.config:
                if any(x is not None for x in (args.seed, args.month, args.random_orders, args.schema_version)):
                    raise ValueError("--config cannot be combined with generation flags")
                config = model_json(args.config, PilotConfiguration)
                task = generate_v2(config, args.output)
            else:
                if args.seed is None:
                    raise ValueError("--seed or --config is required")
                generation = GenerationConfig(
                    seed=args.seed, month=args.month if args.month is not None else "2025-01",
                    random_orders=args.random_orders if args.random_orders is not None else 24,
                )
                task = (generate(generation, args.output) if args.schema_version == "0.1"
                        else generate_v2(default_pilot_config(generation), args.output))
            emit({"task_id": task.task_id, "schema_version": task.schema_version,
                  "bundle": str(args.output), "public": str(args.output / "public")})
            return 0
        if args.command == "validate":
            report = validate_any(args.bundle)
            if args.report:
                write_report(args.report, args.bundle, report.as_dict())
            emit(report.as_dict())
            return 0 if report.accepted else 1
        if args.command == "score":
            report = validate_any(args.bundle)
            if not report.accepted:
                emit({"passed": False, "reason": "bundle failed validation"})
                return 1
            if (not args.sql_file.is_file() or args.sql_file.is_symlink()
                    or args.sql_file.stat().st_size > 16_384):
                raise ValueError("candidate SQL file missing, symlinked or too large")
            sql = args.sql_file.read_text(encoding="utf-8")
            if isinstance(report, ValidationReceipt):
                task, evaluator = load_v2(args.bundle)
                result = score_v2(args.bundle, sql, task, evaluator)
            else:
                task, evaluator = load_bundle(args.bundle)
                result = score_sql(args.bundle / "public/database.sqlite", sql, task, evaluator)
            emit(asdict(result))
            return 0 if result.passed else 1
        if args.command == "schema":
            models = {"public": PublicTaskV2, "private": PrivateEvaluatorV2,
                      "receipt": ValidationReceipt, "config": PilotConfiguration,
                      "dataset": DatasetManifest}
            if args.schema_version == "0.1":
                if args.visibility not in ("public", "private"):
                    raise ValueError("v0.1 has only public/private schemas")
                models = {"public": PublicTask, "private": PrivateEvaluator}
            emit(models[args.visibility].model_json_schema())
            return 0
        if args.command == "pilot":
            report_dict = run_pilot(args.output, args.count, schema_version=args.schema_version)
            emit({k: v for k, v in report_dict.items() if k != "runs"})
            return 0 if report_dict["all_expected"] else 1
        if args.command == "migrate":
            task = migrate_v1(args.source, args.output)
            emit({"task_id": task.task_id, "schema_version": task.schema_version,
                  "bundle": str(args.output)})
            return 0
        if args.command == "compatibility":
            report_dict = run_compatibility(args.output, args.count)
            emit({k: v for k, v in report_dict.items() if k != "runs"})
            return 0 if report_dict["all_expected"] else 1
        if args.command == "validate-manifest":
            dataset = model_json(args.manifest, DatasetManifest)
            emit({"accepted": True, "dataset_id": dataset.dataset_id,
                  "dataset_version": dataset.dataset_version, "entries": len(dataset.entries),
                  "scope": "manifest structure and within-manifest family splits only"})
            return 0
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 2
