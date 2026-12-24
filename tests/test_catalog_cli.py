import contextlib,io,json,tempfile,unittest
from pathlib import Path
from synthforge.cli import main
from synthforge.catalog import generate_family

class CatalogCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def call(self,args):
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):code=main(args)
        return code,out.getvalue(),err.getvalue()
    def test_catalog(self):
        code,out,_=self.call(["catalog"]);self.assertEqual(code,0);self.assertEqual(json.loads(out)["count"],17)
    def test_generate_validate_sql_catalog(self):
        path=self.root/"sql"
        self.assertEqual(self.call(["generate","--family","analytics.ranked_orders","--seed","42","--output",str(path)])[0],0)
        code,out,_=self.call(["validate",str(path)])
        self.assertEqual(code,0);self.assertTrue(json.loads(out)["accepted"])
        priv=json.loads((path/"private/evaluator.json").read_text())
        q=self.root/"ref.sql";q.write_text(priv["oracle"]["reference_sql"])
        self.assertEqual(self.call(["score",str(path),"--sql-file",str(q)])[0],0)
    def test_code_requires_trust_and_reference_passes(self):
        path=self.root/"code";generate_family("software.pagination",42,path)
        reference=path/"private/reference.py"
        self.assertEqual(self.call(["score",str(path),"--python-file",str(reference)])[0],2)
        self.assertEqual(self.call(["score",str(path),"--python-file",str(reference),"--trusted-python"])[0],0)
        starter=path/"public/solution.py"
        code,out,_=self.call(["score",str(path),"--python-file",str(starter),"--trusted-python"])
        self.assertEqual(code,1);self.assertLess(json.loads(out)["score"],1)
    def test_json_report_scoring(self):
        path=self.root/"data";generate_family("data.reconciliation_report",42,path)
        reference=path/"private/expected_output.json"
        self.assertEqual(self.call(["score",str(path),"--json-file",str(reference)])[0],0)
        wrong=self.root/"wrong.json";wrong.write_text('{"mismatches":[],"mismatches":[]}')
        self.assertEqual(self.call(["score",str(path),"--json-file",str(wrong)])[0],1)
    def test_batch_selection(self):
        out=self.root/"suite"
        code,stdout,_=self.call(["suite","--family","analytics.customer_segments","--family","software.pagination","--count-per-family","2","--output",str(out)])
        self.assertEqual(code,0);self.assertEqual(json.loads(stdout)["counts"]["accepted"],4)
        self.assertEqual(self.call(["validate-manifest",str(out/"dataset-manifest.json")])[0],0)
