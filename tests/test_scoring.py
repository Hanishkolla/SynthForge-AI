import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from synthforge.generator import generate
from synthforge.pilot import controls
from synthforge.schema import GenerationConfig
from synthforge.scoring import QueryRejected, QueryResult, grade, run_query, score_sql
from synthforge.validation import load_bundle


class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bundle = Path(self.temp.name) / "task"
        self.config = GenerationConfig(seed=42)
        generate(self.config, self.bundle)
        self.task, self.evaluator = load_bundle(self.bundle)
        self.db = self.bundle / "public/database.sqlite"

    def score(self, sql):
        return score_sql(self.db, sql, self.task, self.evaluator)

    def test_reference_passes(self):
        self.assertTrue(self.score(self.evaluator.reference_sql).passed)

    def test_alternative_cte_passes(self):
        self.assertTrue(self.score(controls(self.config)["alternative_cte"][0]).passed)

    def test_wrong_status_filter_fails(self):
        self.assertFalse(self.score(controls(self.config)["missing_status_filter"][0]).passed)

    def test_wrong_date_filter_fails(self):
        self.assertFalse(self.score(controls(self.config)["missing_date_filter"][0]).passed)

    def test_distinct_amounts_fails(self):
        self.assertFalse(self.score(controls(self.config)["distinct_amounts"][0]).passed)

    def test_wrong_order_fails(self):
        self.assertFalse(self.score(controls(self.config)["wrong_order"][0]).passed)

    def test_wrong_output_columns(self):
        result = run_query(self.db, self.evaluator.reference_sql.replace("AS revenue_cents", "AS x"))
        self.assertEqual(grade(result, self.task, self.evaluator).reason, "incorrect output columns")

    def test_wrong_output_types(self):
        rows = tuple((r.region, float(r.revenue_cents)) for r in self.evaluator.expected_rows)
        result = QueryResult(("region", "revenue_cents"), rows)
        self.assertFalse(grade(result, self.task, self.evaluator).passed)

    def test_missing_result_row(self):
        result = run_query(self.db, self.evaluator.reference_sql)
        self.assertFalse(grade(QueryResult(result.columns, result.rows[:-1]),
                               self.task, self.evaluator).passed)

    def test_sql_errors_safely_rejected(self):
        self.assertEqual(self.score("SELEC x").reason, "query rejected")

    def test_write_rejected_without_modifying_database(self):
        before = self.db.read_bytes()
        self.assertFalse(self.score("DELETE FROM orders").passed)
        self.assertEqual(before, self.db.read_bytes())

    def test_attach_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "ATTACH DATABASE ':memory:' AS other")

    def test_schema_introspection_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "SELECT sql FROM sqlite_master")

    def test_pragma_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "PRAGMA table_info(orders)")

    def test_multiple_statements_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "SELECT 1; SELECT 2")

    def test_unsupported_function_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "SELECT randomblob(999999999)")

    def test_empty_sql_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "  ")

    def test_oversized_sql_rejected(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "SELECT 1 -- " + "x" * 17000)

    def test_result_row_limit(self):
        with self.assertRaises(QueryRejected):
            run_query(self.db, "SELECT a.order_id FROM orders a CROSS JOIN orders b")

    def test_progress_handler_interrupts_expired_query(self):
        with patch("synthforge.scoring._TIMEOUT_SECONDS", 0.0):
            with self.assertRaises(QueryRejected):
                run_query(self.db, "SELECT count(*) FROM orders a CROSS JOIN orders b CROSS JOIN orders c")

    def test_mismatched_evaluator_rejected(self):
        other = self.evaluator.model_copy(update={"task_id": "sf-" + "0" * 24})
        with self.assertRaises(ValueError):
            grade(run_query(self.db, self.evaluator.reference_sql), self.task, other)
