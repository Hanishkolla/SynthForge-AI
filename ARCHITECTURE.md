# Architecture — milestones 1–7

## Milestones 3–7 catalog architecture

The family registry selects a trusted generator by family name and uint32 seed.
SQL, software and ETL generators construct typed blueprints. The shared catalog
materializer emits SQLite/CSV/schema or solution/test/input files, binds v0.2
public/private contracts and writes private reference artifacts. Independent Python
oracle results are computed by the family generators rather than copied from
reference execution. The generic SQL scorer derives its allowed table/columns
from the trusted blueprint. Trusted Python code runs in a fresh subprocess with
JSON input and bounded timeout; the worker receives no expected outputs.

The catalog validator verifies exact inventory, digests, identity, canonical
regeneration and public/private visibility before executing regenerated trusted
references and incorrect controls. It records 12 named checks. The suite admits
validated unique task IDs/content signatures, quarantines invalid or duplicates,
and reports family counts, heuristic difficulty, reference/control outcomes and
lexical instruction overlap. There is no model agent evaluation or secure container
execution. See docs/CATALOG.md.

## Milestone 2 extensions (historical)

`contracts.py` adds five strict v0.2 documents and canonical binding/identity
functions. `v2_bundle.py` adapts the verified SQL pilot to the current contract,
runs version-specific structural, pair-binding and pilot metadata checks, and then
delegates to the nine original executable checks with the declared supported budget.
A validation receipt is written outside the bundle. The CLI automatically dispatches
by explicit matching schemas; migration stages a validated non-destructive copy. The
compatibility experiment checks the original, direct v2 and migrated variants.
No model provider, server, container or additional task generator has been added.
See docs/SCHEMA_V2.md for field visibility and compatibility rules.

## Original vertical slice: scope and design decisions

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

The legacy stable identity uses the family, schema version, generator version and canonical
configuration. v0.2 has an explicit new identity namespace and includes lineage and resource budget. Artifact manifests separately hash actual bytes. Byte-identical SQLite
files are demonstrated in one runtime; different SQLite versions can legitimately
produce different database bytes. The validator checks the logical rows as well.
Generator changes that alter data or semantics require a generator-version bump.

The oracle derives expected results from Python records using integer arithmetic and
customer-to-region mapping. SQL independently implements a filtered join, aggregation,
and ordering. The reference is checked against the Python result. The fixture includes
equal matching amounts (catching DISTINCT), cancelled/pending orders, and orders on
both sides of the month boundary. This is a dual implementation, not formal proof.

Public and private files have separate strict schemas; v0.2 additionally binds their canonical digests and keeps seeds in private metadata. Layout checks reject unknown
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

## M13–19 research pipeline

```mermaid
flowchart LR
  A[Seeded catalog including DevOps] --> B[Canonical validation]
  B --> C[Versioned registry]
  C --> D[Public-only action loop]
  D --> E[SQL / JSON scorer or Docker candidate worker]
  E --> F[Ordered outcome traces]
  F --> G[SQLite experiment store]
  G --> H[Paired benchmark and failure analysis]
  G --> I[Difficulty diagnostics]
  C --> J[Dataset structural and lexical metrics]
  J --> K[Matched mutation diagnostics]
```

One-shot and bounded action provider adapters send only public metadata and
declared artifacts/observations. The private evaluator remains in the researcher
process; candidate Python is routed only to Docker except the existing exact
trusted starter control. Experiment rows bind task IDs, public/private digests,
configuration, status and observed results. Provider requests require explicit
network authorization. Docker is implemented but unverified on a live daemon
here. The M19 DevOps tasks are offline report oracles, not cluster simulators.

## M20–26: composition, safeguarding partitions, training interface

```mermaid
flowchart LR
  A[Six domain generators] --> B[Canonical validation]
  B --> C[Advanced mutation / composition]
  C --> B
  B --> D[Versioned registry with parent split continuity]
  D --> E[Cross-split contamination audit]
  E --> F[Prepared SFT train and validation JSONL]
  E --> G[Public-only held-out prompts]
  F --> H[Optional local PEFT adapter fit]
  G --> I[Optional base vs adapted executable evaluation]
  H --> I
  D --> J[Train-only feedback loop]
  J --> B
  B --> K[Authored negative-candidate probes]
```

The composition recipe contains two validated parent generation descriptors,
and both parent identities survive replay. The contamination audit rebuilds
transitive ancestry from canonical records; the registry refuses lineage edges
across splits. The SFT export uses validated refs only for training/validation.
Held-out target data remains in the researcher-only scorer; no training on
evaluation files. Optional causal LM weights must be user-supplied safetensors.
The actual factor-only linear smoke is separate from this unexecuted LLM path.

## v0.35.0 local operator surface

```mermaid
flowchart LR
  UI[Local research dashboard] --> API[Authenticated REST API]
  API --> J[SQLite job states and audit]
  J --> W[Bounded single worker]
  W --> G[Generator and mutation]
  W --> V[Canonical validation]
  W --> E[Public-only evaluation]
  V --> R[Researcher registry]
  E --> X[SQLite experiments]
  API --> P[Public exports]
  R --> P
```

The operator starts the service on loopback with an environment token and
explicit local source path. The read source and writable workspace are separate.
Public exports include only verified public contracts/artifacts. Training jobs
run the local CPU curriculum proxy; actual model training is explicit CLI only.
