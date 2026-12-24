import unittest

from pydantic import ValidationError

from synthforge.schema import GenerationConfig, PrivateEvaluator, PublicTask, task_id


class SchemaTests(unittest.TestCase):
    def test_config_defaults(self):
        config = GenerationConfig(seed=7)
        self.assertEqual(config.month, "2025-01")
        self.assertEqual(config.random_orders, 24)

    def test_seed_negative_rejected(self):
        with self.assertRaises(ValidationError):
            GenerationConfig(seed=-1)

    def test_seed_overflow_rejected(self):
        with self.assertRaises(ValidationError):
            GenerationConfig(seed=2**32)

    def test_string_seed_rejected(self):
        with self.assertRaises(ValidationError):
            GenerationConfig(seed="7")

    def test_invalid_month_rejected(self):
        for month in ("2025-13", "2025-1", "2025-00", "2000-001", "2100-01", "2025-01-01"):
            with self.subTest(month=month), self.assertRaises(ValidationError):
                GenerationConfig(seed=7, month=month)

    def test_leap_month(self):
        config = GenerationConfig(seed=7, month="2024-02")
        self.assertEqual(config.bounds(), ("2024-02-01", "2024-03-01"))
        self.assertEqual(config.last_day(), "2024-02-29")

    def test_non_leap_month(self):
        self.assertEqual(GenerationConfig(seed=1, month="2025-02").last_day(), "2025-02-28")

    def test_year_boundary(self):
        self.assertEqual(GenerationConfig(seed=1, month="2025-12").bounds(),
                         ("2025-12-01", "2026-01-01"))

    def test_order_count_bounds(self):
        for count in (-1, 5001):
            with self.subTest(count=count), self.assertRaises(ValidationError):
                GenerationConfig(seed=1, random_orders=count)

    def test_unknown_fields_rejected(self):
        with self.assertRaises(ValidationError):
            GenerationConfig(seed=1, secret="no")

    def test_task_identity_depends_on_generation_parameters(self):
        config = GenerationConfig(seed=17)
        variants = [
            GenerationConfig(seed=18),
            GenerationConfig(seed=17, month="2025-02"),
            GenerationConfig(seed=17, random_orders=25),
        ]
        self.assertEqual(task_id(config), task_id(GenerationConfig(seed=17)))
        self.assertEqual(len({task_id(config), *(task_id(v) for v in variants)}), 4)

    def test_public_schema_excludes_evaluator_fields(self):
        properties = PublicTask.model_json_schema()["properties"]
        self.assertFalse({"reference_sql", "expected_rows", "scoring"} & properties.keys())
        self.assertIn("expected_rows", PrivateEvaluator.model_json_schema()["properties"])
