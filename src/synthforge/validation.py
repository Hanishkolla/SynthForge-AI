"""Pilot validator: verify bundle integrity and executable ground truth."""
from __future__ import annotations

import csv
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

from .contracts import ResourceBudget
from .generator import (
    CUSTOMER_COLUMNS, ORDER_COLUMNS, build_public, make_records, manifest_entry,
    python_ground_truth,
)
from .schema import PUBLIC_FILES, PrivateEvaluator, PublicTask, task_id
from .scoring import QueryRejected, run_query, grade


@dataclass(frozen=True)
class Check:
    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ValidationReport:
    task_id: str | None
    checks: tuple[Check, ...]

    @property
    def accepted(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    def as_dict(self) -> dict:
        return {"task_id": self.task_id, "accepted": self.accepted,
                "checks": [asdict(c) for c in self.checks]}


def _check_tree(bundle: Path) -> None:
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("bundle must be a regular directory")
    if {p.name for p in bundle.iterdir()} != {"public", "private"}:
        raise ValueError("unexpected bundle files")
    layouts = {
        "public": PUBLIC_FILES | {"task.json"},
        "private": {"evaluator.json"},
    }
    for dirname, expected in layouts.items():
        directory = bundle / dirname
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"invalid {dirname} directory")
        if {p.name for p in directory.iterdir()} != expected:
            raise ValueError(f"unexpected files in {dirname}")
        for path in directory.iterdir():
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 10_000_000:
                raise ValueError(f"invalid or oversized file: {path.name}")


def load_bundle(bundle: Path) -> tuple[PublicTask, PrivateEvaluator]:
    _check_tree(bundle)
    task = PublicTask.model_validate_json((bundle / "public/task.json").read_bytes())
    evaluator = PrivateEvaluator.model_validate_json((bundle / "private/evaluator.json").read_bytes())
    return task, evaluator


def _csv(path: Path, columns: tuple[str, ...]) -> list[tuple[str, ...]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        if tuple(next(reader, [])) != columns:
            raise ValueError(f"incorrect CSV columns: {path.name}")
        return [tuple(row) for row in reader]


def _db_matches(path: Path, customers: list[tuple], orders: list[tuple]) -> bool:
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        if con.execute("PRAGMA quick_check").fetchone() != ("ok",):
            return False
        objects = con.execute(
            "SELECT type,name FROM sqlite_master ORDER BY type,name"
        ).fetchall()
        if objects != [("table", "customers"), ("table", "orders")]:
            return False
        db_customers = con.execute("SELECT * FROM customers ORDER BY customer_id").fetchall()
        db_orders = con.execute("SELECT * FROM orders ORDER BY order_id").fetchall()
        return db_customers == customers and db_orders == orders
    finally:
        con.close()


def validate(bundle: Path) -> ValidationReport:
    """Validate locally generated, trusted pilot bundles. Never run arbitrary OS commands."""
    try:
        task, evaluator = load_bundle(bundle)
    except (OSError, ValueError) as exc:
        return ValidationReport(None, (Check("layout_and_schema", False, str(exc)),))
    return validate_loaded(bundle, task, evaluator)


def validate_loaded(bundle: Path, task: PublicTask, evaluator: PrivateEvaluator,
                    *, budget: ResourceBudget | None = None) -> ValidationReport:
    """Internal shared executable pilot checks, after layout and schema verification."""
    checks: list[Check] = []

    def record(name: str, passed: bool, failure: str) -> bool:
        checks.append(Check(name, passed, "ok" if passed else failure))
        return passed

    ident = task.task_id
    record("layout_and_schema", True, "")
    identity_ok = record(
        "identity", task.task_id == task_id(task.config) == evaluator.task_id,
        "task identity mismatch",
    )
    manifest_ok = False
    try:
        actual = [manifest_entry(bundle / "public" / item.name) for item in task.artifacts]
        manifest_ok = (
            {item.name for item in task.artifacts} == PUBLIC_FILES
            and len(task.artifacts) == len(PUBLIC_FILES) and actual == task.artifacts
        )
    except (OSError, ValueError):
        pass
    record("artifact_integrity", manifest_ok, "artifact hash, size, or manifest mismatch")
    record("instruction_contract", task == build_public(task.config, task.artifacts),
           "public contract differs from pilot generator")

    customers, orders = make_records(task.config)
    try:
        actual_customers = _csv(bundle / "public/customers.csv", CUSTOMER_COLUMNS)
        actual_orders = _csv(bundle / "public/orders.csv", ORDER_COLUMNS)
        csv_ok = (actual_customers == [tuple(map(str, row)) for row in customers]
                  and actual_orders == [tuple(map(str, row)) for row in orders])
    except (OSError, ValueError, csv.Error):
        csv_ok = False
    record("seed_reproducibility", csv_ok, "CSV does not reproduce from seed")
    try:
        db_ok = _db_matches(bundle / "public/database.sqlite", customers, orders)
    except (OSError, sqlite3.Error):
        db_ok = False
    record("database_consistency", db_ok, "SQLite database differs from generated records")
    oracle_ok = record(
        "independent_oracle", evaluator.expected_rows == python_ground_truth(customers, orders, task.config),
        "private expected rows differ from independent Python oracle",
    )

    try:
        if identity_ok and manifest_ok and db_ok and oracle_ok:
            db = bundle / "public/database.sqlite"
            result1 = run_query(db, evaluator.reference_sql, budget=budget)
            result2 = run_query(db, evaluator.reference_sql, budget=budget)
            record("reference_correctness", grade(result1, task, evaluator).passed,
                   "reference query disagrees with independent oracle")
            record("repeatability", result1 == result2, "reference results differed")
        else:
            record("reference_correctness", False, "prerequisite validation failed")
            record("repeatability", False, "prerequisite validation failed")
    except (QueryRejected, ValueError):
        record("reference_correctness", False, "reference query rejected")
        record("repeatability", False, "reference query not executed twice")
    return ValidationReport(ident, tuple(checks))
