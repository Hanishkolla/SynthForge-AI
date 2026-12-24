import hashlib
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from synthforge.catalog import blueprint, budget_for, generate_family
from synthforge.general_scoring import strict_json_equal, compare_file_state, score_python, score_json, score_general_sql, python_outputs

class GeneralScoringTests(unittest.TestCase):
    def test_json_types_strict(self):
        self.assertFalse(strict_json_equal(True,1))
        self.assertFalse(strict_json_equal(1.0,1))
        self.assertFalse(strict_json_equal({"x":True},{"x":1}))
    def test_json_order_and_extra_fields(self):
        self.assertFalse(strict_json_equal([1,2],[2,1]))
        self.assertFalse(strict_json_equal({"x":1,"y":2},{"x":1}))
        self.assertTrue(strict_json_equal({"b":2,"a":1},{"a":1,"b":2}))
    def test_numeric_tolerance(self):
        self.assertTrue(strict_json_equal(0.30000000000000004,0.3,tolerance=1e-9))
        self.assertFalse(strict_json_equal(0.31,0.3,tolerance=1e-9))
        self.assertFalse(strict_json_equal(float("nan"),0.3,tolerance=1e-9))
    def test_file_state_exact_tree(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"a").write_bytes(b"a")
            digest=hashlib.sha256(b"a").hexdigest()
            self.assertTrue(compare_file_state(root,{"a":digest}))
            (root/"b").write_bytes(b"extra")
            self.assertFalse(compare_file_state(root,{"a":digest}))
    def test_file_state_wrong_hash_and_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"a").write_bytes(b"a")
            self.assertFalse(compare_file_state(root,{"a":"0"*64}))
            self.assertFalse(compare_file_state(root,{"../a":"0"*64}))
    def test_file_state_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"a").write_bytes(b"a")
            try:(root/"link").symlink_to(root/"a")
            except OSError:self.skipTest("symlinks unavailable")
            self.assertFalse(compare_file_state(root,{"a":hashlib.sha256(b"a").hexdigest()}))
    def test_python_explicit_trust_required(self):
        b=blueprint("software.pagination",0)
        with self.assertRaises(ValueError):score_python(b.evaluator.reference,b.evaluator,budget_for(b),trusted=False)
    def test_python_partial_credit(self):
        b=blueprint("software.discount_rounding",0)
        score=score_python(b.evaluator.starter,b.evaluator,budget_for(b),trusted=True)
        self.assertFalse(score.passed)
        self.assertGreater(score.score,0)
        self.assertLess(score.score,1)
        self.assertEqual(score.score,score.points/score.max_points)
    def test_python_runtime_error_rejected(self):
        b=blueprint("software.pagination",0)
        score=score_python("def solve(p): raise ValueError('no')",b.evaluator,budget_for(b),trusted=True)
        self.assertEqual(score.points,0)
    def test_python_syntax_error_rejected(self):
        b=blueprint("software.pagination",0)
        self.assertEqual(score_python("def broken(",b.evaluator,budget_for(b),trusted=True).points,0)
    def test_python_timeout(self):
        b=blueprint("software.pagination",0)
        budget=budget_for(b).model_copy(update={"wall_time_ms":100})
        self.assertIsNone(python_outputs("def solve(p):\n    while True: pass", [{}],budget,trusted=True))
    def test_python_invalid_json_value_rejected(self):
        b=blueprint("software.pagination",0)
        self.assertEqual(score_python("def solve(p): return float('nan')",b.evaluator,budget_for(b),trusted=True).points,0)
    def test_json_report_exact_and_wrong(self):
        b=blueprint("data.reconciliation_report",42)
        self.assertTrue(score_json(b.evaluator.cases[0].expected,b.evaluator).passed)
        self.assertFalse(score_json({"mismatches":[]},b.evaluator).passed)
    def test_sql_alternative_equivalent_and_wrong_columns(self):
        b=blueprint("analytics.duplicate_events",42);m=b.evaluator
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"task";generate_family(b.family,42,p)
            alt="SELECT event_key,event_type,COUNT(event_row_id) AS duplicate_count FROM events GROUP BY event_type,event_key HAVING COUNT(event_row_id)>1 ORDER BY event_key,event_type"
            self.assertTrue(score_general_sql(p/"public/database.sqlite",alt,m,budget_for(b)).passed)
            self.assertFalse(score_general_sql(p/"public/database.sqlite",alt.replace("AS duplicate_count","AS n"),m,budget_for(b)).passed)
    def test_sql_forbidden_introspection_and_write(self):
        b=blueprint("analytics.customer_segments",42);m=b.evaluator
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"task";generate_family(b.family,42,p);db=p/"public/database.sqlite"
            original=db.read_bytes()
            for query in ("SELECT * FROM sqlite_master","DROP TABLE customers","ATTACH DATABASE ':memory:' AS malicious"):
                self.assertFalse(score_general_sql(db,query,m,budget_for(b)).passed)
            self.assertEqual(original,db.read_bytes())
