# SynthForge AI

**Milestones 1–12 — synthetic task generation, mutation, version registry, public-only evaluation and provider interfaces (v0.12.0).**

SynthForge creates reproducible synthetic professional workflows, generates independent
expected outputs, runs executable reference solutions and negative controls, and admits only
validated task instances. This release expands the original SQL pilot to 17 implemented task
families across three domains. It remains a research prototype, not a validated model benchmark or production agent sandbox.

## Verified results

| Measurement | Observed |
|---|---:|
| Automated tests (cumulative) | 247 passed, 0 failed, 1 skipped (live Docker) |
| Prior milestones' tests retained | 219 |
| New task families | 16 |
| Total executable task families (including legacy) | 17 |
| New catalog task instances admitted | 128/128 |
| Executable reference solutions correct | 128/128 |
| Designed incorrect solution controls rejected | 304/304 |
| Exact catalog content signatures | 128 |
| Original SQL pilot revalidated | 24/24 |
| Version migration query comparisons matched | 168/168 |
| Newly validated mutated instances | 63/63 |
| Mutation negative controls rejected | 150/150 |
| Verified local registry versions | 2 |
| Deterministic baseline fully correct | 3/16 attempted (4 abstentions) |
| Live model API calls | 0 |

The current catalog sample has 48 SQL analytics, 40 software repair and 40 data engineering
instances. It is a deterministic convenience sample at eight seeds per family, not 128
independent real-world workflows. See raw reports and [EXPERIMENT_RESULTS.md](EXPERIMENT_RESULTS.md).
The separately downloadable dataset snapshot contains the actual catalog bundles, validation
receipts, manifest, and experiment report, including **researcher-only** private answer files.

## What works

- 7 SQL analytics task families including the original monthly-revenue pilot.
- 5 Python software repair families with buggy starters, executable public examples, hidden
  fixtures, and trusted reference implementations.
- 5 data engineering families covering latest-record dedup, incremental version-aware
  upsert, schema normalization, quality rejection, and JSON reconciliation reporting.
- v0.2 public/private contracts, SHA-256 artifacts, deterministic identities, and migration
  from the original v0.1 SQL pilot.
- General executable SQL grading, strict structured JSON comparison, numeric tolerance for
  averages, partial-credit per-case scoring, standalone exact file-state comparison.
- A 12-check catalog validator; regenerates trusted materials before evaluating references,
  rejects tampered data, checks known incorrect solutions, and writes validation receipts.
- Configurable family selection/batch seed range, admission/quarantine, exact fingerprint
  duplicate checks and lexical template-overlap diagnostics.

- Five deterministic, replayable mutation operators; canonical parent IDs and revalidation.
- Local content-addressed registry, immutable version directories, structural deduplication,
  stable family split assignments and verified rollback.
- Docker worker configuration, bounded output, timeout and cleanup checks (live test pending).
- Public-only deterministic baseline and trace reports, no model training.
- OpenAI-compatible and Anthropic Messages adapters, opt-in network calls, environment keys,
  structured proposal validation and usage fields; exercised with mock HTTP only.

## Quick start

Python 3.11+; Pydantic is the only direct dependency. No paid API, GPU, Docker, model
download, or other services required. **Do not run untrusted Python submissions.** The
trusted runner is a local subprocess with a timeout, not a security sandbox. An opt-in Docker worker is implemented but live execution is unverified here. Model Python never falls back to the trusted runner.

### Windows PowerShell

Extract the ZIP and open PowerShell inside the `SynthForge-AI` folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m synthforge catalog
.\.venv\Scripts\python.exe -m synthforge generate --family analytics.payment_reconciliation --seed 42 --output runs/sql-reconcile
.\.venv\Scripts\python.exe -m synthforge validate runs/sql-reconcile --report runs/sql-reconcile-receipt.json
.\.venv\Scripts\python.exe -m synthforge suite --count-per-family 8 --output runs/catalog-pilot
.\.venv\Scripts\python.exe -m synthforge validate-manifest runs/catalog-pilot/dataset-manifest.json
```

For a Python repair task, inspect the public solution and examples:
```powershell
.\.venv\Scripts\python.exe -m synthforge generate --family software.inventory_reservation --seed 42 --output runs/inventory
.\.venv\Scripts\python.exe -m synthforge validate runs/inventory
.\.venv\Scripts\python.exe -m synthforge score runs/inventory --python-file runs/inventory/private/reference.py --trusted-python
```

The last command is a researcher-only reference smoke test, **not** an agent evaluation.
To try a repair yourself, copy the public solution to a separate trusted scratch directory,
edit it, run public tests and score your own code with the explicit trust flag. Never give
an agent the complete bundle. The generator refuses existing output directories.

### Linux/macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m synthforge catalog
.venv/bin/python -m synthforge generate --family analytics.payment_reconciliation --seed 42 --output runs/sql-reconcile
.venv/bin/python -m synthforge validate runs/sql-reconcile --report runs/sql-reconcile-receipt.json
.venv/bin/python -m synthforge suite --count-per-family 8 --output runs/catalog-pilot
.venv/bin/python -m synthforge validate-manifest runs/catalog-pilot/dataset-manifest.json
```

Verified on Linux x86-64, Python 3.12.16, SQLite 3.55.0 and Pydantic 2.13.4.
The CI matrix includes Windows and Python 3.11, but it was not executed here.

## Architecture

```mermaid
flowchart LR
    R[Family registry + seed] --> G[Procedural generator]
    G --> P[Public SQLite / CSV / Python starter / JSON]
    G --> O[Independent expected output]
    O --> E[Private reference + cases + rubric]
    P --> V[Schema, manifest and reproducibility validation]
    E --> V
    V --> S[Read-only SQL / trusted Python / JSON scores]
    S --> C[Reference + negative controls]
    C --> A{Admission}
    A -->|Valid and unique| D[Accepted bundle + dataset manifest]
    A -->|Invalid or duplicate| Q[Quarantine + reasons]
```

## Original pilot compatibility

Existing Milestones 1 and 2 commands remain supported; no new catalog family is exposed
through the legacy v0.1 schema.

```bash
python -m synthforge generate --seed 42 --output runs/original-pilot
python -m synthforge validate runs/original-pilot
python -m synthforge score runs/original-pilot --sql-file examples/solution.sql
python -m synthforge pilot --count 24 --output runs/legacy-pilot
python -m synthforge compatibility --count 24 --output runs/compatibility
```

## Repository map

| Path | Purpose |
|---|---|
| `src/synthforge/catalog.py` | Registered catalog and bundle materialization |
| `src/synthforge/sql_families.py` | Six additional seeded SQL families and Python oracles |
| `src/synthforge/software_families.py` | Five Python repair families |
| `src/synthforge/data_families.py` | Five ETL/report families |
| `src/synthforge/general_scoring.py` | General executable scorers and trusted worker |
| `src/synthforge/catalog_validation.py` | Regeneration, integrity, executable validation |
| `src/synthforge/suite.py` | Batch admission, quarantine, manifest, overlap diagnostics |
| `src/synthforge/contracts.py` | Versioned task lifecycle contracts retained from M2 |
| `tests/` | 248 automated tests including one optional live Docker test |
| `examples/` | Current and legacy bundles, catalog examples |
| `reports/` | Actual executed pilot results, test logs and environment |
| `docs/CATALOG.md` | Family and scoring guide |
| `docs/SCHEMA_V2.md` | Schema/migration specification |
| `PROGRESS.md` | Verified milestone scopes and deferred requirements |

## Next milestone batch

M13–17: next agent/experiment and research quality work as defined by the project roadmap. Live Docker execution and live model evaluation remain explicitly pending. See [Milestones 8–12 guide](docs/MILESTONES_8_12.md) for commands, evidence, and limitations.

MIT license; see LICENSE.
