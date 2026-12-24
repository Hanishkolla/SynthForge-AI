"""Reproducible schema migration and executable behavior parity experiment."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .contracts import default_pilot_config
from .generator import generate
from .pilot import controls
from .schema import GenerationConfig, PUBLIC_FILES
from .scoring import score_sql
from .validation import load_bundle, validate
from .v2_bundle import generate_v2, load_v2, migrate_v1, score_v2, validate_v2


def run_compatibility(output: Path, count: int = 24) -> dict:
    if not 1 <= count <= 100:
        raise ValueError("count must be 1–100")
    output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    outcomes: list[dict] = []
    totals = {"legacy_valid": 0, "direct_v2_valid": 0, "migrated_valid": 0,
              "artifact_parity": 0, "identity_parity": 0, "public_contract_parity": 0,
              "query_comparisons": 0, "query_matches": 0}
    months = ("2024-02", "2025-01", "2025-12")
    for seed in range(count):
        root = output / f"task-{seed:03}"
        legacy_dir, direct_dir, migrated_dir = (root / name for name in ("v1", "v2", "migrated"))
        config = GenerationConfig(seed=seed, month=months[seed % len(months)])
        generate(config, legacy_dir)
        generate_v2(default_pilot_config(config), direct_dir)
        migrate_v1(legacy_dir, migrated_dir)
        legacy, legacy_eval = load_bundle(legacy_dir)
        direct, direct_eval = load_v2(direct_dir)
        migrated, migrated_eval = load_v2(migrated_dir)

        parity = {
            "legacy_valid": validate(legacy_dir).accepted,
            "direct_v2_valid": validate_v2(direct_dir).accepted,
            "migrated_valid": validate_v2(migrated_dir).accepted,
            "artifact_parity": all(
                (legacy_dir / "public" / name).read_bytes()
                == (direct_dir / "public" / name).read_bytes()
                == (migrated_dir / "public" / name).read_bytes() for name in PUBLIC_FILES),
            "identity_parity": direct.task_id == migrated.task_id,
            "public_contract_parity": direct == migrated,
        }
        for key, passed in parity.items():
            totals[key] += int(passed)
        queries = {"reference": (legacy_eval.reference_sql, True), **controls(config)}
        comparisons = {}
        for name, (query, expected) in queries.items():
            scores = [
                score_sql(legacy_dir / "public/database.sqlite", query, legacy, legacy_eval),
                score_v2(direct_dir, query, direct, direct_eval),
                score_v2(migrated_dir, query, migrated, migrated_eval),
            ]
            match = scores[0] == scores[1] == scores[2] and scores[0].passed == expected
            totals["query_comparisons"] += 1
            totals["query_matches"] += int(match)
            comparisons[name] = {
                "expected_pass": expected, "legacy_pass": scores[0].passed,
                "direct_v2_pass": scores[1].passed, "migrated_pass": scores[2].passed,
                "match": match,
            }
        outcomes.append({"seed": seed, "month": config.month, "legacy_id": legacy.task_id,
                         "v2_id": direct.task_id, "checks": parity, "queries": comparisons})
    good = all(totals[k] == count for k in ("legacy_valid", "direct_v2_valid", "migrated_valid",
                                           "artifact_parity", "identity_parity",
                                           "public_contract_parity"))
    report = {
        "experiment": "milestone_2_schema_compatibility",
        "sample_size": count, "months_cycled": list(months), "seeds": list(range(count)),
        "counts": totals,
        "all_expected": good and totals["query_matches"] == totals["query_comparisons"],
        "elapsed_seconds": round(time.perf_counter() - start, 6),
        "scope": "Same-runtime schema migration parity, single task family, no agent/model evaluation",
        "runs": outcomes,
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
