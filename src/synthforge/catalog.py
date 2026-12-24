"""Registered family-based generation using v0.2 lifecycle contracts."""
from __future__ import annotations
import csv
import hashlib
import io
import json
import sqlite3
import tempfile
from pathlib import Path
from .contracts import (
    ArtifactOracle, CostEstimate, DatasetMembership, Difficulty, GenerationRecord,
    Lineage, OutputColumn, OutputSpec, PrivateArtifact, PrivateEvaluatorV2, PublicArtifact,
    PublicTaskV2, QualityMetric, ResourceBudget, RubricCriterion, ScoringRubric, SqlOracle,
    ToolSpec, compute_task_id, digest_model, validate_pair,
)
from .data_families import DATA_FAMILIES, data_blueprint
from .devops_families import DEVOPS_FAMILIES, devops_blueprint
from .document_families import DOCUMENT_FAMILIES, document_blueprint
from .ai_families import AI_FAMILIES, ai_blueprint
from .materials import Blueprint, FileData, PythonMaterial, SqlMaterial
from .software_families import SOFTWARE_FAMILIES, software_blueprint
from .sql_families import SQL_FAMILIES, sql_blueprint
from .schema import FAMILY

CATALOG_FAMILIES = SQL_FAMILIES+SOFTWARE_FAMILIES+DATA_FAMILIES+DEVOPS_FAMILIES+DOCUMENT_FAMILIES+AI_FAMILIES
ALL_FAMILIES = (FAMILY,)+CATALOG_FAMILIES
COMPOSED_FAMILY = 'composition.report_pair'
SUPPORTED_CATALOG_FAMILIES = CATALOG_FAMILIES+(COMPOSED_FAMILY,)
DATASET_ID="synthforge.catalog.pilot"
DATASET_VERSION="0.7.0"

def blueprint(family: str, seed: int) -> Blueprint:
    if type(seed) is not int or not 0<=seed<2**32:raise ValueError("seed must be a uint32")
    if family in SQL_FAMILIES:return sql_blueprint(family,seed)
    if family in SOFTWARE_FAMILIES:return software_blueprint(family,seed)
    if family in DATA_FAMILIES:return data_blueprint(family,seed)
    if family in DEVOPS_FAMILIES:return devops_blueprint(family,seed)
    if family in DOCUMENT_FAMILIES:return document_blueprint(family,seed)
    if family in AI_FAMILIES:return ai_blueprint(family,seed)
    raise ValueError("unknown catalog task family")

def budget_for(b: Blueprint) -> ResourceBudget:
    return ResourceBudget(wall_time_ms=1000 if isinstance(b.evaluator,SqlMaterial) else 3000,
                          max_tool_calls=1,max_input_bytes=16384,max_result_rows=100,
                          max_memory_mib=None,max_tokens=None)

def json_bytes(value) -> bytes:
    return (json.dumps(value,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+"\n").encode()

def _json(value,role):return FileData(json_bytes(value),role,"application/json")
def _python(source,role):return FileData(source.encode(),role,"text/x-python")

_PUBLIC_TESTS = """import json
import unittest
from pathlib import Path
from solution import solve

class PublicExamples(unittest.TestCase):
    def test_examples(self):
        for case in json.loads(Path(__file__).with_name('public_cases.json').read_text()):
            with self.subTest(case=case['name']):
                self.assertEqual(solve(case['input']),case['expected'])

if __name__=='__main__':
    unittest.main()
"""

def _materialize(b: Blueprint, staged: Path) -> tuple[dict[str,FileData],dict[str,FileData]]:
    m=b.evaluator
    if isinstance(m,SqlMaterial):
        public={}
        db=staged/"public/database.sqlite"
        con=sqlite3.connect(db)
        try:
            for table in m.tables:
                con.execute(f"CREATE TABLE {table.name} ({','.join(n+' '+ty for n,ty in table.columns)})")
                con.executemany(f"INSERT INTO {table.name} VALUES ({','.join('?' for _ in table.columns)})",table.rows)
                buf=io.StringIO(newline="");writer=csv.writer(buf,lineterminator="\n")
                writer.writerow([n for n,_ in table.columns]);writer.writerows(table.rows)
                public[table.name+".csv"]=FileData(buf.getvalue().encode(),"input","text/csv")
            con.commit()
        finally:con.close()
        public["database.sqlite"]=FileData(db.read_bytes(),"environment","application/vnd.sqlite3")
        public["schema.json"]=_json({t.name:dict(t.columns) for t in m.tables},"supporting_material")
        private={"negative-controls.json":_json(m.negatives,"evaluator")}
        return public,private
    cases=[{"name":c.name,"input":c.input,"expected":c.expected} for c in m.cases]
    public={"solution.py":_python(m.starter,"environment")}
    private={"reference.py":_python(m.reference,"reference_solution"),
             "harness.json":_json({"kind":"trusted_python_cases","function":m.function,
                                  "submission":m.submission},"evaluator"),
             "hidden_cases.json":_json([x for x,c in zip(cases,m.cases) if not c.public],"hidden_test")}
    if m.submission=="json":
        public["input.json"]=_json(m.cases[0].input,"input")
        if b.domain=="document_intelligence":
            from .contracts import safe_relative_path
            for document in m.cases[0].input["documents"]:
                name="documents/"+document["doc_id"]+".txt"
                safe_relative_path(name)
                if name in public:raise ValueError("duplicate document id")
                public[name]=FileData(document["text"].encode(),"input","text/plain")
        private["expected_output.json"]=_json(m.cases[0].expected,"expected_output")
    else:
        public["public_cases.json"]=_json([x for x,c in zip(cases,m.cases) if c.public],"public_test")
        public["test_public.py"]=_python(_PUBLIC_TESTS,"public_test")
    return public,private

def _model_artifacts(files, model):
    return tuple(model(path=path,role=data.role,media_type=data.media_type,
                       sha256=hashlib.sha256(data.content).hexdigest(),size_bytes=len(data.content))
                 for path,data in sorted(files.items()))

def _contracts(b: Blueprint, seed: int, public_files, private_files, *,
               record_override: GenerationRecord | None = None,
               lineage_override: Lineage | None = None,
               budget_override: ResourceBudget | None = None,
               dataset_version: str = DATASET_VERSION) -> tuple[PublicTaskV2,PrivateEvaluatorV2]:
    budget=budget_override or budget_for(b);m=b.evaluator
    if b.domain=="devops_reliability" and dataset_version==DATASET_VERSION:dataset_version="0.19.0"
    if b.domain in ("document_intelligence","ai_engineering") and dataset_version==DATASET_VERSION:dataset_version="0.26.0"
    record=record_override or GenerationRecord(generator_id=b.family,generator_version="1.0",method="procedural",
                            seed=seed,parameters={},provenance="synthetic; no external data",synthetic_only=True)
    lineage=lineage_override or Lineage(parent_task_ids=(),mutations=())
    task_id=compute_task_id(b.domain,b.family,record,lineage,budget)
    artifacts=_model_artifacts(public_files,PublicArtifact)
    priv_artifacts=_model_artifacts(private_files,PrivateArtifact)
    if isinstance(m,SqlMaterial):
        output=OutputSpec(kind="sql_rows",description="Exact ordered SQL rows; numeric averages use 1e-9 tolerance.",
                          columns=tuple(OutputColumn(name=n,data_type=t) for n,t in m.columns),ordered=True)
        tools=(ToolSpec(name="sqlite_select",description="Read-only query against supplied SQLite database"),
               ToolSpec(name="csv_inspection",description="Inspect public CSV and schema.json"))
        oracle=SqlOracle(kind="sql_exact_rows",reference_sql=m.reference,columns=tuple(n for n,_ in m.columns),rows=m.rows)
        rubric=ScoringRubric(criteria=(RubricCriterion(criterion_id="exact_result",description="Correct columns, types and ordered rows",points=1),),
                            passing_points=1,policy="all_or_nothing")
        constraints=("Read-only SQL","Use exact column names and ordering","Amounts are integer cents unless numeric average requested")
    else:
        output=OutputSpec(kind="structured_json" if m.submission=="json" else "file_state",
                          description="Submit JSON report" if m.submission=="json" else "Submit repaired solution.py defining solve(payload)",columns=(),ordered=False)
        tools=(ToolSpec(name="local_python",description="Edit trusted local solution.py and inspect public inputs/tests"),)
        oracle=ArtifactOracle(kind="artifact_evaluator",reference_solution_path="reference.py",
                              evaluator_path="harness.json",expected_output_path="expected_output.json" if m.submission=="json" else None)
        rubric=ScoringRubric(criteria=tuple(RubricCriterion(criterion_id=c.name,description="Expected case output",points=1) for c in m.cases),
                            passing_points=len(m.cases),policy="partial_credit" if len(m.cases)>1 else "all_or_nothing")
        constraints=("Standard-library Python only for code submissions","No external data or services","Exact JSON output values and types")
    task=PublicTaskV2(schema_version="0.2",kind="public_task",task_id=task_id,domain=b.domain,
                      subdomain=b.subdomain,family=b.family,title=b.title,
                      professional_context=b.context or {"data_analytics":"Retail analytics team preparing auditable reports.",
                      "software_engineering":"Software developer fixing a regression in a small service module.",
                      "data_engineering":"Data engineer repairing a reproducible ETL or reconciliation workflow.",
                      "devops_reliability":"Site reliability engineer investigating a synthetic incident with offline service evidence.",
                      "document_intelligence":"An operations analyst extracts and reconciles information from synthetic documents.",
                      "ai_engineering":"An AI engineer validates a reproducible offline retrieval or agent workflow."}[b.domain],
                      instructions=b.instructions,artifacts=artifacts,
                      initial_environment=tuple(x.path for x in artifacts if x.role in ("input","environment")),
                      available_tools=tools,constraints=constraints,public_tests=tuple(x.path for x in artifacts if x.role=="public_test"),
                      expected_output=output,difficulty=Difficulty(level=b.difficulty,calibration="heuristic",evidence_ref=None),
                      resource_budget=budget)
    private=PrivateEvaluatorV2(schema_version="0.2",kind="private_evaluator",task_id=task_id,public_sha256=digest_model(task),
             generation=record,lineage=lineage,dataset=DatasetMembership(dataset_id=DATASET_ID,dataset_version=dataset_version,family_group=b.family,split="pilot"),
             private_artifacts=priv_artifacts,hidden_tests=tuple(x.path for x in priv_artifacts if x.role=="hidden_test"),
             oracle=oracle,rubric=rubric,estimated_cost=CostEstimate(external_api_usd_micros=0,note="No paid API; local compute cost unmeasured."),
             quality_metrics=tuple(QualityMetric(name=n,status="unmeasured",value=None,unit=None,evidence_ref=None) for n in
                                   ("diversity","realism","difficulty","correctness","learnability","efficiency")),
             migration=None,validation_policy="catalog_v1")
    validate_pair(task,private)
    return task,private

def generate_family(family: str, seed: int, output: Path) -> PublicTaskV2:
    return materialize_blueprint(blueprint(family,seed),seed,output)

def materialize_blueprint(b: Blueprint, seed: int, output: Path, *,
                          record_override: GenerationRecord | None = None,
                          lineage_override: Lineage | None = None,
                          budget_override: ResourceBudget | None = None,
                          dataset_version: str = DATASET_VERSION) -> PublicTaskV2:
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    if output.exists() or output.is_symlink():raise FileExistsError(f"bundle exists: {output}")
    with tempfile.TemporaryDirectory(prefix=".synthforge-catalog-",dir=output.parent) as temp:
        stage=Path(temp)/"bundle";(stage/"public").mkdir(parents=True);(stage/"private").mkdir(mode=0o700)
        public,private=_materialize(b,stage)
        task,evaluator=_contracts(b,seed,public,private,record_override=record_override,
            lineage_override=lineage_override,budget_override=budget_override,dataset_version=dataset_version)
        for directory,files in (("public",public),("private",private)):
            for name,file in files.items():
                path=stage/directory/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(file.content)
        (stage/"public/task.json").write_text(task.model_dump_json(indent=2)+"\n",encoding="utf-8")
        (stage/"private/evaluator.json").write_text(evaluator.model_dump_json(indent=2)+"\n",encoding="utf-8")
        if output.exists() or output.is_symlink():raise FileExistsError(f"bundle exists: {output}")
        stage.rename(output)
    return task

def list_families() -> list[dict]:
    result=[{"family":FAMILY,"domain":"data_analytics","submission":"sql","legacy_compatible":True}]
    for name in CATALOG_FAMILIES:
        b=blueprint(name,0); submission="sql" if isinstance(b.evaluator,SqlMaterial) else b.evaluator.submission
        result.append({"family":name,"domain":b.domain,"submission":submission,"legacy_compatible":False})
    return result
