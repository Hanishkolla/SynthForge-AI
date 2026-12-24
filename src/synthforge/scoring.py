"""Bounded read-only query scoring for trusted local research use.

SQLite controls are defense in depth, not a general-purpose agent sandbox.
"""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

from .contracts import ResourceBudget
from .schema import PrivateEvaluator, PublicTask

_ALLOWED_FUNCTIONS = frozenset({
    "sum", "count", "min", "max", "avg", "total", "coalesce", "ifnull", "nullif",
    "abs", "round", "lower", "upper", "trim", "substr", "substring", "date",
    "strftime", "length", "case", "typeof", "iif",
    "row_number", "rank", "dense_rank", "lag", "lead",
})
_ALLOWED_COLUMNS = {
    "customers": {"customer_id", "region", ""},
    "orders": {"order_id", "customer_id", "order_date", "status", "amount_cents", ""},
}
_TIMEOUT_SECONDS = 1.0
_MAX_ROWS = 100
_MAX_SQL_BYTES = 16_384
_MAX_RESULT_BYTES = 2_000_000


class QueryRejected(ValueError):
    """Query violated an execution constraint or is invalid."""


@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[tuple[object, ...], ...]


@dataclass(frozen=True)
class Score:
    passed: bool
    score: int
    reason: str


def _authorize(action: int, arg1: str | None, arg2: str | None,
               db: str | None, source: str | None, *, columns=None) -> int:
    columns = _ALLOWED_COLUMNS if columns is None else columns
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        if db == "main" and arg1 in columns and arg2 in columns[arg1]:
            return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in _ALLOWED_FUNCTIONS:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY


def run_query(db: Path, sql: str, *, budget: ResourceBudget | None = None,
              allowed_columns: dict[str, set[str]] | None = None) -> QueryResult:
    max_bytes = min(_MAX_SQL_BYTES, budget.max_input_bytes) if budget else _MAX_SQL_BYTES
    max_rows = min(_MAX_ROWS, budget.max_result_rows) if budget else _MAX_ROWS
    timeout = min(_TIMEOUT_SECONDS, budget.wall_time_ms / 1000) if budget else _TIMEOUT_SECONDS
    try:
        if not isinstance(sql,str) or not sql.strip() or len(sql.encode("utf-8"))>max_bytes:
            raise QueryRejected("empty or oversized SQL")
    except UnicodeError:raise QueryRejected("invalid SQL encoding") from None
    if not db.is_file() or db.is_symlink():
        raise QueryRejected("database missing or not a regular file")
    deadline = time.monotonic() + timeout
    con=None
    try:
        con=sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True,timeout=timeout)
        con.execute("PRAGMA query_only=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        con.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, max_bytes)
        con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        con.setlimit(sqlite3.SQLITE_LIMIT_COMPOUND_SELECT, 20)
        con.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 100)
        con.set_authorizer(lambda *args: _authorize(*args, columns=allowed_columns))
        con.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
        cursor = con.execute(sql)
        if cursor.description is None:
            raise QueryRejected("expected a tabular result")
        rows=[];size=0
        for row in cursor:
            if len(rows)>=max_rows:raise QueryRejected("result row limit exceeded")
            size+=sum(len(v.encode("utf-8")) if isinstance(v,str) else len(v) if isinstance(v,bytes) else 16 for v in row)
            if size>_MAX_RESULT_BYTES:raise QueryRejected("result byte limit exceeded")
            if time.monotonic()>=deadline:raise QueryRejected("query timed out")
            rows.append(row)
        return QueryResult(tuple(col[0] for col in cursor.description),tuple(rows))
    except (sqlite3.Error, UnicodeError, OSError) as exc:
        # Avoid disclosing SQL or private evaluator content in score feedback.
        raise QueryRejected("invalid, restricted, or timed-out SQL") from exc
    finally:
        if con is not None:con.close()


def grade(result: QueryResult, task: PublicTask, evaluator: PrivateEvaluator) -> Score:
    if task.task_id != evaluator.task_id:
        raise ValueError("task/evaluator mismatch")
    if list(result.columns) != task.expected_columns:
        return Score(False, 0, "incorrect output columns")
    expected = tuple((row.region, row.revenue_cents) for row in evaluator.expected_rows)
    if any(len(row) != 2 or type(row[0]) is not str or type(row[1]) is not int
           for row in result.rows):
        return Score(False, 0, "incorrect output types")
    if result.rows != expected:
        return Score(False, 0, "incorrect result")
    return Score(True, 1, "correct")


def score_sql(db: Path, sql: str, task: PublicTask, evaluator: PrivateEvaluator,
              *, budget: ResourceBudget | None = None) -> Score:
    try:
        return grade(run_query(db, sql, budget=budget), task, evaluator)
    except QueryRejected:
        return Score(False, 0, "query rejected")
