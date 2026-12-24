import csv
from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from synthforge.generator import generate, make_records, python_ground_truth
from synthforge.schema import GenerationConfig
from synthforge.validation import load_bundle


class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = GenerationConfig(seed=42)

    def test_exact_reproduction_same_runtime(self):
        a, b = self.root / "a", self.root / "b"
        generate(self.config, a)
        generate(self.config, b)
        for relative in ("public/task.json", "public/orders.csv", "public/customers.csv",
                         "public/database.sqlite", "private/evaluator.json"):
            with self.subTest(file=relative):
                self.assertEqual((a / relative).read_bytes(), (b / relative).read_bytes())

    def test_different_seeds_vary_dataset(self):
        self.assertNotEqual(make_records(self.config), make_records(GenerationConfig(seed=43)))

    def test_no_overwrite(self):
        target = self.root / "task"
        generate(self.config, target)
        original = (target / "public/task.json").read_bytes()
        with self.assertRaises(FileExistsError):
            generate(GenerationConfig(seed=1), target)
        self.assertEqual(original, (target / "public/task.json").read_bytes())

    def test_public_private_separation(self):
        task_dir = self.root / "task"
        generate(self.config, task_dir)
        self.assertEqual({p.name for p in (task_dir / "public").iterdir()},
                         {"task.json", "orders.csv", "customers.csv", "database.sqlite"})
        public = json.loads((task_dir / "public/task.json").read_text())
        self.assertNotIn("reference_sql", public)
        self.assertNotIn("expected_rows", public)
        self.assertTrue((task_dir / "private/evaluator.json").is_file())

    def test_csv_database_agree(self):
        bundle = self.root / "task"
        task = generate(self.config, bundle)
        with (bundle / "public/orders.csv").open(newline="") as handle:
            with closing(sqlite3.connect(bundle / "public/database.sqlite")) as con:
                rows = list(csv.reader(handle))
                sql_rows = con.execute("SELECT * FROM orders ORDER BY order_id").fetchall()
        self.assertEqual(rows[1:], [list(map(str, r)) for r in sql_rows])
        self.assertEqual(task.split, "pilot")

    def test_valid_foreign_keys(self):
        customers, orders = make_records(self.config)
        ids = {c[0] for c in customers}
        self.assertTrue(all(o[1] in ids for o in orders))
        self.assertEqual(len({o[0] for o in orders}), len(orders))

    def test_known_boundary_case_independent_oracle(self):
        cfg = GenerationConfig(seed=1)
        customers = [(1, "East"), (2, "West")]
        orders = [
            (1, 1, "2025-01-01", "paid", 100),
            (2, 1, "2025-01-31", "paid", 100),
            (3, 1, "2025-02-01", "paid", 900),
            (4, 1, "2024-12-31", "paid", 600),
            (5, 2, "2025-01-08", "pending", 500),
            (6, 2, "2025-01-08", "cancelled", 800),
        ]
        self.assertEqual([(r.region, r.revenue_cents) for r in python_ground_truth(customers, orders, cfg)],
                         [("East", 200)])

    def test_zero_random_orders_has_controlled_fixtures(self):
        customers, orders = make_records(GenerationConfig(seed=7, random_orders=0))
        self.assertEqual(len(customers), 12)
        self.assertEqual(len(orders), 9)
        self.assertEqual(len(python_ground_truth(customers, orders, self.config)), 4)

    def test_task_evaluator_identity_matches(self):
        bundle = self.root / "task"
        generate(self.config, bundle)
        task, evaluator = load_bundle(bundle)
        self.assertEqual(task.task_id, evaluator.task_id)
