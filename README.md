# SynthForge AI

**Milestone 2 — versioned task contracts and schema compatibility (v0.2.0)**

SynthForge AI explores how reproducible procedural task generation and executable
evaluation can create reliable training and evaluation data for AI agents.
Milestone 2 extends the verified Milestone 1 SQL vertical slice with a versioned
public/private lifecycle contract, configurable resource bounds, strict validation,
backward-compatible migration, and researcher-only validation receipts.

## Verified results

| Measurement | Executed result |
|---|---:|
| Automated tests (cumulative) | 147 passed, 0 failed, 0 skipped |
| Original Milestone 1 regression tests | 64 passed |
| New Milestone 2 tests | 83 passed |
| Current pilot tasks accepted / reference correct | 24/24 each |
| Positive/negative control outcomes matched | 144/144 |
| Legacy, directly generated v2 and migrated v2 bundles valid | 24/24 each |
| Artifact bytes, v2 IDs and public contracts preserved in compatibility study | 24/24 each |
| Query outcome parity across all three bundle variants | 168/168 |

These are deterministic single-family correctness and migration experiments, not
AI model evaluation or training results. Raw reports, manifests, and validation
receipts are included in `reports/`. See [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md).

## What works

- Seeded monthly retail revenue tasks with synthetic customers/orders, calendar
  boundaries, excluded statuses and equal paid amounts.
- Public instructions, safe artifact references and expected output; private generator
  configuration, seed, provenance, lineage, split, oracle, rubric, cost and quality metadata.
- Strict Pydantic 0.2 contracts and five JSON Schemas; v0.1 schema and execution support.
- Canonical public contract SHA-256 bound to the private evaluator; distinct v2 identity.
- Family-disjoint manifest checking within a supplied manifest; no production registry.
- Explicit schema migration that validates old bundles, copies data unchanged, and
  records source identity without overwriting the source.
- Twelve v2 validation checks on the valid pilot path; typed validation receipt.
- Read-only bounded SQL scoring accepting equivalent SQL solutions.
- Configurable pilot time, SQL length and row limits, one candidate query at a time.
- CLI generation, validation, scoring, schemas, manifests, migration, experiments.

## Quick start

Python 3.11+ required. Pydantic is the only direct runtime dependency. No API key, GPU,
Docker, Redis or external database is required in this milestone.

### Windows PowerShell

Extract the project ZIP and open the terminal in the `SynthForge-AI` folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m synthforge generate --config examples/pilot-config-v2.json --output runs/demo-v2
.\.venv\Scripts\python.exe -m synthforge validate runs/demo-v2 --report runs/demo-v2-receipt.json
.\.venv\Scripts\python.exe -m synthforge score runs/demo-v2 --sql-file examples/solution.sql
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m synthforge pilot --count 24 --output runs/pilot-v2
.\.venv\Scripts\python.exe -m synthforge migrate examples/pilot_task --output runs/migrated-v2
.\.venv\Scripts\python.exe -m synthforge compatibility --count 24 --output runs/compatibility-v2
.\.venv\Scripts\python.exe -m synthforge validate-manifest runs/pilot-v2/dataset-manifest.json
```

If Python 3.12 is unavailable, use `py -3.11`. No activation is required. Use fresh
output paths for reruns; existing bundles or reports are not overwritten.

### Linux/macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m synthforge generate --config examples/pilot-config-v2.json --output runs/demo-v2
.venv/bin/python -m synthforge validate runs/demo-v2 --report runs/demo-v2-receipt.json
.venv/bin/python -m synthforge score runs/demo-v2 --sql-file examples/solution.sql
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m synthforge pilot --count 24 --output runs/pilot-v2
.venv/bin/python -m synthforge migrate examples/pilot_task --output runs/migrated-v2
.venv/bin/python -m synthforge compatibility --count 24 --output runs/compatibility-v2
.venv/bin/python -m synthforge validate-manifest runs/pilot-v2/dataset-manifest.json
```

Verified runtime: Linux x86-64, Python 3.12.16, SQLite 3.55.0, Pydantic 2.13.4.
See `reports/milestone2-environment.json`. Windows and Python 3.11 are defined in
the CI matrix, not observed passes in this workspace. The editable install was verified
locally with preinstalled dependencies, not a clean internet dependency resolution.

## Inspect the examples

- `examples/pilot_task/`: original v0.1 bundle, retained unchanged.
- `examples/pilot_task_v2/`: current v0.2 bundle.
- `examples/pilot-config-v2.json`: researcher-only generation configuration.
- `examples/solution.sql`: researcher-only reference example for January 2025.

```text
pilot_task_v2/
├── public/
│   ├── task.json
│   ├── customers.csv
│   ├── orders.csv
│   └── database.sqlite
└── private/
    └── evaluator.json
```

Only the public folder is meant for eventual agent environments. v2 omits the seed,
generation parameters, split, lineage, reference, expected rows, hidden-test references,
and rubric from the public document. Private metadata, receipts, configs, solutions
and the repository's generator source stay in the research process. This is logical
separation, not an OS sandbox or secret benchmark.

## Architecture

```mermaid
flowchart LR
    C[Strict v2 pilot configuration] --> G[Verified procedural generator]
    G --> A[Public artifacts]
    G --> O[Independent Python oracle]
    A --> P[Public task v0.2]
    O --> E[Private lifecycle evaluator v0.2]
    P --> E
    P --> V[Contract binding and executable validation]
    E --> V
    V --> R[Private validation receipt]
    V --> S[Read-only SQL scoring]
    L[Valid v0.1 bundle] --> M[Non-destructive migration]
    M --> P
    M --> E
```

Version v0.2 is now the CLI default. Legacy behavior remains available using
`generate --schema-version 0.1`, `pilot --schema-version 0.1` and
`schema public --schema-version 0.1`. Validation and scoring dispatch automatically
by matching explicit bundle versions. See [docs/SCHEMA_V2.md](docs/SCHEMA_V2.md) for
identity and versioning semantics.

## Repository map

| Path | Purpose |
|---|---|
| `src/synthforge/schema.py` | Legacy v0.1 models and generation config |
| `src/synthforge/contracts.py` | Generic v0.2 lifecycle models and invariants |
| `src/synthforge/v2_bundle.py` | SQL pilot adapter, migration and typed receipts |
| `src/synthforge/compatibility.py` | Reproducible version parity study |
| `src/synthforge/` | Existing generator, validation, scoring, pilot and CLI |
| `tests/` | Original 64 tests plus 83 M2 tests |
| `schemas/v0.2/` | Public, private, receipt, config, dataset JSON Schemas |
| `schemas/` | Original v0.1 public/private schemas |
| `examples/` | Legacy/current task bundles and sample config |
| `reports/` | Actual versioned test logs, experiment reports, receipts, manifest |
| `docs/` | CLI, schema and interview reference |
| `PROGRESS.md` | Milestone status and roadmap |
| `KNOWN_ISSUES.md` | Remaining limitations |

Read [ARCHITECTURE.md](ARCHITECTURE.md), [RESEARCH_METHODOLOGY.md](RESEARCH_METHODOLOGY.md),
[DATASET_CARD.md](DATASET_CARD.md), [BENCHMARK_METHODOLOGY.md](BENCHMARK_METHODOLOGY.md),
[SECURITY.md](SECURITY.md), and [LIMITATIONS.md](LIMITATIONS.md).

## Next milestone

Milestone 3 will expand the SQL generator beyond one monthly revenue family with
new independently scored SQL task families, deterministic edge cases and designed
negative controls. It must preserve both supported schemas and all regression tests.

MIT license; see LICENSE.
