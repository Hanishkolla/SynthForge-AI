"""Deterministically generate a pilot analytics task with independent ground truth."""
from __future__ import annotations

import csv
import hashlib
import random
import shutil
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path

from .schema import (
    REGIONS, GenerationConfig, ManifestEntry, PrivateEvaluator, PublicTask, RevenueRow,
    task_id,
)

Customer = tuple[int, str]
Order = tuple[int, int, str, str, int]
CUSTOMER_COLUMNS = ("customer_id", "region")
ORDER_COLUMNS = ("order_id", "customer_id", "order_date", "status", "amount_cents")
STATUSES = ("paid", "pending", "cancelled")


def make_records(config: GenerationConfig) -> tuple[list[Customer], list[Order]]:
    rng = random.Random(config.seed)
    customers = [(i + 1, region) for i, region in enumerate(REGIONS)]
    customers += [(i, rng.choice(REGIONS)) for i in range(5, 13)]
    start, end = config.bounds()
    day_before = (date.fromisoformat(start) - timedelta(days=1)).isoformat()
    # Purpose-built edge cases: equal valid amounts, boundaries, excluded statuses.
    amount = rng.randint(100, 20_000)
    raw: list[tuple[int, str, str, int]] = [
        (1, start, "paid", amount),
        (1, config.last_day(), "paid", amount),
        (2, start, "paid", rng.randint(100, 20_000)),
        (3, start, "paid", rng.randint(100, 20_000)),
        (4, config.last_day(), "paid", rng.randint(100, 20_000)),
        (1, start, "pending", 85_000),
        (2, start, "cancelled", 92_000),
        (3, day_before, "paid", 100_001),
        (4, end, "paid", 100_002),
    ]
    for _ in range(config.random_orders):
        offset = rng.randrange((date.fromisoformat(end) - date.fromisoformat(start)).days + 8) - 4
        order_day = (date.fromisoformat(start) + timedelta(days=offset)).isoformat()
        raw.append((rng.randint(1, 12), order_day, rng.choice(STATUSES), rng.randint(1, 50_000)))
    return customers, [(i, *row) for i, row in enumerate(raw, 1)]


def python_ground_truth(
    customers: list[Customer], orders: list[Order], config: GenerationConfig,
) -> list[RevenueRow]:
    """Independent procedural oracle; integer arithmetic avoids rounding errors."""
    regions = dict(customers)
    totals: dict[str, int] = {}
    start, end = config.bounds()
    for _, customer, ordered, status, cents in orders:
        if status == "paid" and start <= ordered < end:
            region = regions[customer]
            totals[region] = totals.get(region, 0) + cents
    return [RevenueRow(region=r, revenue_cents=totals[r]) for r in sorted(totals)]


def reference_sql(config: GenerationConfig) -> str:
    start, end = config.bounds()
    return (
        "SELECT c.region AS region, SUM(o.amount_cents) AS revenue_cents\n"
        "FROM orders o JOIN customers c ON c.customer_id = o.customer_id\n"
        f"WHERE o.status = 'paid' AND o.order_date >= '{start}' AND o.order_date < '{end}'\n"
        "GROUP BY c.region ORDER BY c.region ASC;"
    )


def manifest_entry(path: Path) -> ManifestEntry:
    payload = path.read_bytes()
    return ManifestEntry(name=path.name, sha256=hashlib.sha256(payload).hexdigest(),
                         size_bytes=len(payload))


def write_csv(path: Path, columns: tuple[str, ...], rows: list[tuple]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(columns)
        writer.writerows(rows)


def write_db(path: Path, customers: list[Customer], orders: list[Order]) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE customers (
                customer_id INTEGER PRIMARY KEY,
                region TEXT NOT NULL CHECK (region IN ('East','North','South','West'))
            );
            CREATE TABLE orders (
                order_id INTEGER PRIMARY KEY,
                customer_id INTEGER NOT NULL REFERENCES customers(customer_id),
                order_date TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('paid','pending','cancelled')),
                amount_cents INTEGER NOT NULL CHECK (amount_cents > 0)
            );
        """)
        con.executemany("INSERT INTO customers VALUES (?,?)", customers)
        con.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", orders)
        con.commit()
    finally:
        con.close()


def build_public(config: GenerationConfig, artifacts: list[ManifestEntry]) -> PublicTask:
    start, end = config.bounds()
    return PublicTask(
        task_id=task_id(config), title="Calculate monthly paid revenue by region",
        professional_context=(
            "A retail analytics team needs the month-end paid-order revenue report "
            "for the finance reconciliation process."
        ),
        instructions=(
            f"Using the SQLite database, return one row per customer region with at least "
            f"one paid order from {start} inclusive to {end} exclusive. "
            "Sum amount_cents for every matching order, including orders with equal amounts, "
            "and sort by region ascending. Return exactly the columns region and revenue_cents."
        ),
        available_tools=["SQLite SELECT", "CSV inspection"],
        constraints=["Read-only SQL", "Integer cents, not dollars", "Sort by region ascending"],
        expected_columns=["region", "revenue_cents"],
        config=config, artifacts=artifacts,
    )


def generate(config: GenerationConfig, output: Path) -> PublicTask:
    """Write a self-contained bundle. Refuse to overwrite an existing path."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"bundle already exists: {output}")
    tmp = Path(tempfile.mkdtemp(prefix=".synthforge-", dir=output.parent))
    try:
        public, private = tmp / "public", tmp / "private"
        public.mkdir()
        private.mkdir(mode=0o700)
        customers, orders = make_records(config)
        write_csv(public / "customers.csv", CUSTOMER_COLUMNS, customers)
        write_csv(public / "orders.csv", ORDER_COLUMNS, orders)
        write_db(public / "database.sqlite", customers, orders)
        artifacts = [manifest_entry(public / name) for name in
                     ("customers.csv", "orders.csv", "database.sqlite")]
        task = build_public(config, artifacts)
        evaluator = PrivateEvaluator(
            task_id=task.task_id, reference_sql=reference_sql(config),
            expected_rows=python_ground_truth(customers, orders, config),
        )
        (public / "task.json").write_text(task.model_dump_json(indent=2) + "\n", encoding="utf-8")
        (private / "evaluator.json").write_text(evaluator.model_dump_json(indent=2) + "\n", encoding="utf-8")
        # No concurrent writers to the same bundle are supported in this pilot.
        if output.exists():
            raise FileExistsError(f"bundle already exists: {output}")
        tmp.rename(output)
        return task
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
