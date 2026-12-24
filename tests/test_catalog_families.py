"""Per-family independent expected output and artifact reproducibility checks."""
import tempfile
import unittest
from pathlib import Path
from synthforge.catalog import CATALOG_FAMILIES, ALL_FAMILIES, blueprint, generate_family, list_families
from synthforge.catalog_validation import validate_catalog_detailed, load_catalog, content_fingerprint
from synthforge.materials import SqlMaterial

class CatalogFamilyTests(unittest.TestCase):
    def test_registered_family_counts(self):
        records=list_families()
        self.assertEqual(len(records),32)
        self.assertEqual(sum(r['domain']=='document_intelligence' for r in records),5)
        self.assertEqual(sum(r['domain']=='ai_engineering' for r in records),5)
        self.assertEqual(sum(r["domain"]=="devops_reliability" for r in records),5)
        self.assertEqual(len(ALL_FAMILIES),len(set(ALL_FAMILIES)))
        self.assertEqual(sum(r["domain"]=="data_analytics" for r in records),7)
        self.assertEqual(sum(r["domain"]=="software_engineering" for r in records),5)
        self.assertEqual(sum(r["domain"]=="data_engineering" for r in records),5)

    def test_invalid_seed_rejected(self):
        for seed in (-1,2**32,True,"42"):
            with self.subTest(seed=seed),self.assertRaises(ValueError):blueprint(CATALOG_FAMILIES[0],seed)

    def test_unknown_family_rejected(self):
        with self.assertRaises(ValueError):blueprint("not.registered",42)

def reference_test(family):
    def test(self):
        with tempfile.TemporaryDirectory() as d:
            bundle=Path(d)/"task"
            task=generate_family(family,42,bundle)
            result=validate_catalog_detailed(bundle)
            self.assertTrue(result.receipt.accepted,result.receipt.as_dict())
            self.assertEqual(len(result.receipt.checks),12)
            self.assertTrue(result.reference.passed)
            self.assertTrue(all(not c.passed for c in result.controls.values()))
            self.assertEqual(task.family,family)
            b=blueprint(family,42)
            if isinstance(b.evaluator,SqlMaterial):self.assertEqual(len(result.controls),3)
            else:self.assertEqual(len(result.controls),2)
    return test

def determinism_test(family):
    def test(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c=(Path(d)/name for name in ("a","b","c"))
            generate_family(family,1,a);generate_family(family,1,b);generate_family(family,2,c)
            task_a,priv_a=load_catalog(a);task_b,priv_b=load_catalog(b);task_c,_=load_catalog(c)
            self.assertEqual(task_a,task_b)
            self.assertEqual(priv_a,priv_b)
            for path in a.rglob("*"):
                if path.is_file():self.assertEqual(path.read_bytes(),(b/path.relative_to(a)).read_bytes())
            self.assertNotEqual(task_a.task_id,task_c.task_id)
            self.assertNotEqual(content_fingerprint(task_a),content_fingerprint(task_c))
    return test

for family in CATALOG_FAMILIES:
    key=family.replace(".","_")
    setattr(CatalogFamilyTests,"test_reference_and_controls_"+key,reference_test(family))
    setattr(CatalogFamilyTests,"test_deterministic_artifacts_"+key,determinism_test(family))
