"""Local deterministic pilot. Results describe controls, never model performance."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .generator import generate
from .schema import GenerationConfig
from .scoring import score_sql
from .validation import load_bundle, validate


def controls(config: GenerationConfig) -> dict[str, tuple[str, bool]]:
    start, end = config.bounds()
    where = f"o.order_date >= '{start}' AND o.order_date < '{end}'"
    base = " FROM orders o JOIN customers c ON o.customer_id=c.customer_id "
    columns = "SELECT c.region AS region, SUM(o.amount_cents) AS revenue_cents"
    group = " GROUP BY c.region ORDER BY c.region"
    return {
        "alternative_cte": (
            "WITH paid AS (SELECT customer_id, amount_cents FROM orders "
            f"WHERE status='paid' AND order_date >= '{start}' AND order_date < '{end}') "
            "SELECT c.region AS region, SUM(p.amount_cents) AS revenue_cents "
            "FROM paid p JOIN customers c ON c.customer_id=p.customer_id"
            " GROUP BY c.region ORDER BY c.region", True,
        ),
        "missing_status_filter": (columns + base + "WHERE " + where + group, False),
        "missing_date_filter": (columns + base + "WHERE o.status='paid'" + group, False),
        "distinct_amounts": (
            columns.replace("SUM(o.amount_cents)", "SUM(DISTINCT o.amount_cents)")
            + base + f"WHERE o.status='paid' AND {where}" + group, False,
        ),
        "wrong_order": (
            columns + base + f"WHERE o.status='paid' AND {where}" + group + " DESC", False,
        ),
        "destructive_statement": ("DELETE FROM orders", False),
    }


def run_pilot(output: Path, count: int = 12) -> dict:
    if not 1 <= count <= 100:
        raise ValueError("count must be 1–100")
    output.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    runs: list[dict] = []
    counts = {"validated": 0, "reference_correct": 0, "control_checks": 0,
              "control_matches": 0}
    months = ("2024-02", "2025-01", "2025-12")
    for seed in range(count):
        config = GenerationConfig(seed=seed, month=months[seed % len(months)])
        bundle = output / f"task-{seed:03}"
        generated = generate(config, bundle)
        report = validate(bundle)
        task, evaluator = load_bundle(bundle)
        db = bundle / "public/database.sqlite"
        ref = score_sql(db, evaluator.reference_sql, task, evaluator)
        results = {}
        counts["validated"] += int(report.accepted)
        counts["reference_correct"] += int(ref.passed)
        for name, (query, expected) in controls(config).items():
            result = score_sql(db, query, task, evaluator)
            matches = result.passed == expected
            counts["control_checks"] += 1
            counts["control_matches"] += int(matches)
            results[name] = {"expected_pass": expected, "observed_pass": result.passed,
                             "matches": matches}
        runs.append({
            "task_id": generated.task_id, "seed": seed, "month": config.month,
            "validated": report.accepted, "reference_correct": ref.passed,
            "controls": results,
        })
    report = {
        "experiment": "milestone_1_pilot_correctness",
        "sample_size": count, "seeds": list(range(count)), "months_cycled": list(months),
        "counts": counts,
        "all_expected": (
            counts["validated"] == count and counts["reference_correct"] == count
            and counts["control_matches"] == counts["control_checks"]
        ),
        "elapsed_seconds": round(time.perf_counter() - start, 6),
        "scope": "single deterministic task family; no model evaluation or training",
        "runs": runs,
    }
    (output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
