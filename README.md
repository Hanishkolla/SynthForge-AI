# SynthForge AI

**Milestone 1 — verified offline synthetic task pipeline (v0.1.0)**

SynthForge AI is a research-engineering portfolio project exploring how procedural task
generation and executable evaluation can create reliable training and evaluation data
for AI agents. This release demonstrates a small end-to-end system, not a trained model
or multi-domain benchmark.

## Research problem

Generated tasks should have clear instructions, reproducible artifacts, correct solutions
and objective scoring. Generating large datasets before verifying these properties risks
training or evaluating agents on defective tasks. The first milestone establishes a
correctness baseline using a professional SQL analytics workflow.

## What works

- Seeded monthly retail revenue tasks with synthetic customers and orders, including
  calendar boundaries, non-paid orders, and equal paid amounts.
- Public Pydantic task contract, private evaluator contract, and generated JSON Schemas.
- CSV and SQLite materialization, SHA-256 artifact manifests, stable task identities.
- Independent Python integer-arithmetic oracle and executable SQL reference.
- Nine validation checks, including seed reproduction, artifact integrity, database
  agreement and reference repeatability.
- Read-only, bounded SQL scoring accepting equivalent SQL solutions.
- CLI generation, validation, scoring, schema export and pilot controls.
- A sample generated task, a seeded pilot report, and unit/integration tests.

### Verified results

| Check | Observed result |
|---|---:|
| Automated tests | 64 passed, 0 failed, 0 skipped |
| Pilot task instances | 24 |
| Accepted by validator | 24/24 |
| Reference SQL correct | 24/24 |
| Alternative correct CTE accepted | 24/24 |
| Incorrect/restricted control queries rejected | 120/120 |
| All control outcomes | 144/144 |

Actual execution logs are in `reports/`. These are one-family deterministic correctness
controls, not model success rates, statistical significance, difficulty calibration,
expert realism or evidence of learning.

## Quick start

Python 3.11+ is required; Pydantic is the only direct runtime dependency. No API keys,
GPU, Redis, Docker or external database are required for this milestone.

### Windows PowerShell

Extract the project ZIP and open a terminal in the `SynthForge-AI` folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m synthforge generate --seed 42 --output runs/demo
.\.venv\Scripts\python.exe -m synthforge validate runs/demo
.\.venv\Scripts\python.exe -m synthforge score runs/demo --sql-file examples/solution.sql
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m synthforge pilot --count 24 --output runs/pilot
```

If Python 3.12 is not installed, use `py -3.11` with the same remaining commands.
No PowerShell activation is needed. An existing output directory is intentionally rejected;
choose a new path for another run, e.g. `runs/demo-2`.

### Linux/macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m synthforge generate --seed 42 --output runs/demo
.venv/bin/python -m synthforge validate runs/demo
.venv/bin/python -m synthforge score runs/demo --sql-file examples/solution.sql
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m synthforge pilot --count 24 --output runs/pilot
```

The verified runtime was Linux x86-64, Python 3.12.16, SQLite 3.55.0 and Pydantic
2.13.4. `requirements-verified.txt` records dependency versions from that run.
When available, reproduce exact dependencies with `python -m pip install -r
requirements-verified.txt` before editable install. Python 3.11 and Windows are CI
targets, not yet observed passes in this workspace. The GitHub Actions workflow is defined
but not executed here.

## Inspect the example

```text
examples/pilot_task/
├── public/
│   ├── task.json
│   ├── customers.csv
│   ├── orders.csv
│   └── database.sqlite
└── private/
    └── evaluator.json
```

The public task asks for integer-cent paid revenue per region within a specified month.
The candidate writes a SELECT query against the public database. The researcher grades
the query using the private oracle. **Only the public folder belongs in an eventual agent
workspace.** The private folder, this repository's solutions, and pilot logs are
researcher material. This pilot is open and not a hidden benchmark.

Use `python -m synthforge --help` for commands. Exit codes: 0 success, 1
validation/scoring/pilot failure, 2 invalid arguments or operational error.

## Architecture

```mermaid
flowchart LR
    C[Versioned seed + config] --> G[Procedural generator]
    G --> P[Public instructions + CSV + SQLite]
    G --> O[Independent Python oracle]
    O --> E[Private evaluator]
    P --> V[Validation pipeline]
    E --> V
    V --> Q{Accepted?}
    Q -->|Yes| S[Bounded read-only SQL scoring]
    Q -->|No| R[Structured rejection report]
    S --> T[Control outcome report]
```

## Repository map

| Path | Purpose |
|---|---|
| `src/synthforge/` | Typed Python implementation |
| `tests/` | Schema, generator, validation, scoring and CLI tests |
| `schemas/` | Versioned generated JSON Schemas |
| `examples/` | One validated bundle and researcher-only SQL |
| `reports/` | Actual test log, pilot report, and runtime metadata |
| `docs/` | Setup, CLI and interview guide |
| `PROGRESS.md` | Milestone acceptance and forward roadmap |
| `KNOWN_ISSUES.md` | Honest remaining limitations |
| `.github/workflows/ci.yml` | Planned cross-platform verification in GitHub Actions |

Read [ARCHITECTURE.md](ARCHITECTURE.md), [RESEARCH_METHODOLOGY.md](RESEARCH_METHODOLOGY.md),
[EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md), [SECURITY.md](SECURITY.md),
[DATASET_CARD.md](DATASET_CARD.md), and [LIMITATIONS.md](LIMITATIONS.md).

## Next milestone

Milestone 2 will expand the task schema into full versioned lifecycle contracts,
including lineage, splits, scoring rubrics, artifact references, validation status and
migration policy. It must retain all pilot behavior and regression tests.

MIT license; see LICENSE.
