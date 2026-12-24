import sqlite3
import tempfile
import unittest
from pathlib import Path
from synthforge.sql_families import SQL_FAMILIES, sql_blueprint
from synthforge.scoring import run_query, QueryRejected

class SQLFamiliesTests(unittest.TestCase):
    def test_independent_references_and_negative_controls(self):
        for family in SQL_FAMILIES:
            for seed in (0,1,42,99):
                with self.subTest(family=family,seed=seed), tempfile.TemporaryDirectory() as d:
                    material=sql_blueprint(family,seed).evaluator
                    db=Path(d)/"db.sqlite"
                    con=sqlite3.connect(db)
                    try:
                        for t in material.tables:
                            con.execute(f"CREATE TABLE {t.name} ({','.join(n+' '+ty for n,ty in t.columns)})")
                            con.executemany(f"INSERT INTO {t.name} VALUES ({','.join('?' for _ in t.columns)})",t.rows)
                        con.commit()
                    finally: con.close()
                    allowed={t.name:{n for n,_ in t.columns}|{""} for t in material.tables}
                    result=run_query(db,material.reference,allowed_columns=allowed)
                    self.assertEqual(result.columns,tuple(n for n,_ in material.columns))
                    self.assertEqual(result.rows,material.rows)
                    for name,query in material.negatives.items():
                        try: wrong=run_query(db,query,allowed_columns=allowed)
                        except QueryRejected: continue
                        self.assertNotEqual(wrong.rows,material.rows,name)
    def test_seed_reproducibility(self):
        for name in SQL_FAMILIES:
            self.assertEqual(sql_blueprint(name,5),sql_blueprint(name,5))
            self.assertNotEqual(sql_blueprint(name,5),sql_blueprint(name,6))
    def test_unknown_family(self):
        with self.assertRaises(ValueError): sql_blueprint("unknown",1)
