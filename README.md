# SynthForge AI

**A reproducible synthetic task generation and agent evaluation framework.**

Local research release v0.35.1. Includes an authenticated dashboard, executable evaluations and public dataset exports.

SynthForge creates reproducible synthetic professional workflows, generates independent
expected outputs, runs executable reference solutions and negative controls, and admits only
validated task instances. This release expands the original SQL pilot to 32 directly generated task
families across six domains, plus one separately composed report family. It remains a research prototype, not a validated model benchmark or production agent sandbox.

## Verified results

| Measurement | Observed |
|---|---:|
| Automated tests (cumulative) | 442 passed, 0 failed, 1 skipped (live Docker) |
| Previous regression tests retained | 374 (including optional live Docker test) |
| Catalog families added beyond legacy pilot | 31 root + 1 composed |
| Directly generated families (including legacy) | 32 |
| Catalog root task instances admitted (SQL, software, ETL, DevOps, document and AI releases) | 248/248 |
| Catalog root executable references correct | 248/248 |
| Catalog root incorrect solution controls rejected | 544/544 |
| Distinct catalog task IDs (root + derived) | 380 (326 public / 310 logical fingerprints) |
| All distinct task IDs including legacy | 404 |
| Executable generalization attempts | 108 |
| Replayed catalog family representatives | 32/32 byte-identical |
| Public export formats verified | 6 |
| Curriculum CPU proxy (random / easy-to-hard / reverse) | 100% / 100% / 96% mean held-out routing accuracy |
| Original SQL pilot revalidated | 24/24 |
| Version migration query comparisons matched | 168/168 |
| Newly validated mutated instances | 63/63 |
| Mutation negative controls rejected | 150/150 |
| Verified local registry snapshots | 7 across five local registries (including prior releases) |
| Balanced registry snapshot | 84 tasks across 21 catalog families |
| Deterministic control-policy evaluations | 252 |
| New DevOps instances | 40/40 validated |
| Matched parent-child mutation pairs | 63 |
| New document/AI task instances | 80/80 admitted after initial duplicate correction |
| Advanced mutation attempts | 14 accepted / 15 (1 no-op rejected) |
| Composed tasks | 6/6 validated |
| Reward-hacking negative probe controls | 248/248 rejected |
| Clean split snapshot | 32 tasks, 316 cross-split pairs audited |
| Train-only feedback | 4 unique additions, 3 stronger-case replacements, 6 extra private cases |
| SFT prepared rows | 16 train, 6 validation, 10 public-only evaluation |
| Actual CPU low-rank smoke validation MSE | 0.281835 to 0.017655 |
| Actual LLM fine-tuning runs | 0 |
| Live model API calls | 0 |

The combined catalog roots have 48 SQL analytics, 40 software repair, 40 data engineering,
40 DevOps, 40 document intelligence and 40 AI engineering instances. The 84-task policy comparison uses four seeds per each of 21
catalog families. These are procedural convenience samples, not independent real-world workflows. See [experiment results](docs/experiment-results.md) and the original reports.
The accompanying private dataset snapshot contains the actual catalog bundles, validation
receipts, manifest, and experiment report, including **researcher-only** private answer files.

## Start the research dashboard

Install with `python -m pip install -e ".[web,parquet]"`, then run `python start_synthforge.py`. The launcher detects the sibling research dataset and prints a fresh local token and URL. See [docs/setup-and-reproduction.md](docs/setup-and-reproduction.md) for Windows/Linux setup and [docs/reliability-and-security-checks.md](docs/reliability-and-security-checks.md) for the patch verification evidence. The API binds to localhost and requires a locally configured bearer token. The researcher archive is optional for an empty generation workspace, but required to populate previous release experiments.

## Documentation

| Topic | Guide |
|---|---|
| Installation, API and reproducibility | [Setup and reproduction](docs/setup-and-reproduction.md) |
| Architecture and task contracts | [System architecture](docs/system-architecture.md) · [Task schema](docs/task-schema-v2.md) |
| Generators and command line | [Task catalog](docs/task-catalog.md) · [CLI reference](docs/cli-reference.md) |
| Mutation, registry and worker isolation | [Agent runtime](docs/mutation-registry-and-agent-runtime.md) |
| Metrics and benchmarks | [Agent evaluation](docs/agent-evaluation-and-benchmarking.md) |
| Split integrity and training | [Dataset quality and training](docs/dataset-quality-and-training.md) |
| Research evidence | [Experiment results](docs/experiment-results.md) · [Research paper](docs/research-paper.md) |
| Release history and limitations | [Version history](docs/version-history.md) · [Research limitations](docs/research-limitations.md) |

## What works

- 7 SQL analytics task families including the original monthly-revenue pilot.
- 5 Python software repair families with buggy starters, executable public examples, hidden
  fixtures, and trusted reference implementations.
- 5 data engineering families covering latest-record dedup, incremental version-aware
  upsert, schema normalization, quality rejection, and JSON reconciliation reporting.
- Five offline DevOps/reliability report families: dependency impact, latency/error regression,
  deployment audit, circuit breaker replay, and sustained resource pressure.
- Five document and five AI engineering families with actual synthetic text and offline evidence.
- Advanced input transformations, two-parent compositions, transitive split audits and reward probes.
- Train-only controlled dataset improvement and checksummed split-safe SFT preparation.
- Optional local PEFT LoRA and held-out evaluation code; actual pure CPU low-rank smoke only.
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
- Bounded public action trajectories with read, SQL preview, virtual Python edit, Docker-only
  public test, submission, rejection/recovery and safe trace metadata.
- Dataset structural and lexical TF-IDF diversity metrics, matched mutation comparisons,
  workflow-completeness realism proxies and an external review rubric.
- Agent-specific isotonic difficulty diagnostics, leave-family-out prediction, observable
  failure taxonomy and review overlay.
- Transactional SQLite experiment tracking, versioned dataset fingerprints, paired
  deterministic/control/provider benchmarking, family-cluster bootstrap and optional
  user-supplied pricing estimates. No live model benchmark results.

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

The original SQL pilot and schema v2 commands remain supported; no new catalog family is exposed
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
| `src/synthforge/contracts.py` | Versioned task lifecycle contracts introduced in schema v0.2 |
| `tests/` | 443 discovered tests including one optional live Docker test |
| `src/synthforge/trajectory.py` | Public-only action loop |
| `src/synthforge/quality_metrics.py` | Diversity, realism proxies, matched mutations |
| `src/synthforge/calibration.py` | Difficulty diagnostics |
| `src/synthforge/failures.py` | Observable failure categories and review |
| `src/synthforge/experiments.py`, `benchmark.py` | SQLite tracking and paired evaluation |
| `src/synthforge/devops_families.py` | 5 offline incident generators |
| `examples/` | Current and legacy bundles, catalog examples |
| `reports/` | Actual executed pilot results, test logs and environment |
| `docs/task-catalog.md` | Family and scoring guide |
| `docs/task-schema-v2.md` | Schema/migration specification |
| `docs/version-history.md` | Release history and remaining research work |

## Documentation and open work

See [Final release guide](docs/setup-and-reproduction.md), [Research paper](docs/research-paper.md), [Benchmark card](docs/benchmark-card.md), [Portfolio guide](docs/project-overview-and-interview.md). Live Docker, expert realism, actual provider/LLM experiments, visual Chromium test and GitHub publication remain pending.

MIT license; see LICENSE.
