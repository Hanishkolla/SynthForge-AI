# Architecture — milestone 1

## Scope and design decisions

A local-first vertical slice minimizes confounders: no network, model provider, distributed
worker or web frontend. Files and SQLite are adequate for a tiny validated dataset. Pydantic
gives typed validation and machine-readable API contracts; stdlib unittest needs no extra
dependency. FastAPI, SQLAlchemy/PostgreSQL, Redis/Celery, Docker, a dashboard,
embeddings and model training will be introduced only when their milestones need them.

## Components and trust boundaries

```text
Researcher control process
  GenerationConfig -> deterministic Generator
     |-- public/ task.json, orders.csv, customers.csv, database.sqlite
     |-- private/ evaluator.json
     |       independent Python oracle + SQL reference
  Validator -> accepted/rejected report
  SQL scorer -> read-only public DB -> exact row grader using private evaluator
  Pilot -> per-task records and aggregate report

Future agent environment (not implemented)
  receives only a copy of public/ -> proposes query/action
  no private evaluator, host secrets, source tree or researcher process
```

### Module contracts

| Module | Responsibility |
|---|---|
| schema | Strict versioned Pydantic models; stable hash of canonical generation parameters |
| generator | Seeded records, known fixtures, SQLite/CSV artifacts, private expected results |
| validation | Fail-closed bundle layout, schema, identity, manifest, reproducibility, correctness |
| scoring | SQLite authorization, progress callback, result/type comparison, score |
| pilot | Generate independent instances, run fixed controls, store per-task JSON results |
| cli | Argument validation, local commands, JSON output, deterministic exit status |

The stable identity uses the family, schema version, generator version and canonical
configuration. Artifact manifests separately hash actual bytes. Byte-identical SQLite
files are demonstrated in one runtime; different SQLite versions can legitimately
produce different database bytes. The validator checks the logical rows as well.
Generator changes that alter data or semantics require a generator-version bump.

The oracle derives expected results from Python records using integer arithmetic and
customer-to-region mapping. SQL independently implements a filtered join, aggregation,
and ordering. The reference is checked against the Python result. The fixture includes
equal matching amounts (catching DISTINCT), cancelled/pending orders, and orders on
both sides of the month boundary. This is a dual implementation, not formal proof.

Public and private files have separate strict schemas. Layout checks reject unknown
files and symlinks. Private evaluator fields are forbidden in the public schema. These
are local data-model boundaries; filesystem separation is not process isolation.

## Infrastructure and compute

| Component | Pilot | Later architecture (not implemented) |
|---|---|---|
| Metadata/store | Files + SQLite | PostgreSQL, versioned artifacts/object storage |
| Validation | Single local process | Dedicated bounded workers and quarantine |
| Queue | None | Redis/Celery or simpler durable queue after measurement |
| Execution | Read-only SQLite | Disposable non-root containers and network/resource caps |
| Model interface | No model | Provider-independent adapters and trajectories |
| Research tracking | JSON reports | Versioned experiments, tabular exports, optional MLflow |
| UI/API | CLI | FastAPI + React dashboard using actual results |

A normal CPU laptop with Python 3.11+ and about 1 GB of free storage is sufficient to try
the pilot (estimate, not measured minimum). GPU and budgeted API access are not necessary.
The observed workspace was Linux x86-64 with 9 visible logical CPUs and about 9.7 GiB visible
RAM; Docker CLI and NVIDIA tooling were unavailable. The code does not use GPU or parallel
workers. See runtime metadata for exact software versions.

## Reliability principles

- No publication if validation is not accepted.
- No overwrite of existing output paths; generation uses a staging directory and rename.
- No network calls or credentials in this release.
- No arbitrary filesystem commands from candidate SQL.
- New generators must include independent ground truth and designed negative controls.
- Never reuse an evaluation family for training when testing generalization.

Concurrency, versioned registry, production storage, cleanup of rejected bundles, APIs,
and robust sandboxing are deferred rather than simulated with placeholders.
