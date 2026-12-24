# Version history

## v0.1.0 — SQL correctness pilot

| Acceptance criterion | Status |
|---|---|
| Existing repository and environment inspected | Met; no existing source repository, Linux runtime recorded |
| Minimum viable scope defined | Met; one task family |
| Research hypotheses and experiment design documented | Met |
| Architecture with public/private separation | Met (logical pilot boundary only) |
| Initial package, configuration, directory structure and Git workflow | Met |
| Working seeded task generator | Met |
| Executable independent oracle and read-only SQL scorer | Met |
| Automated validation with positive and negative controls | Met |
| Local tests run and actual logs recorded | Met: 64 passed |
| Reproducible 24-instance pilot | Met: 24 valid, 144/144 controls |
| Windows/Linux commands, limitations and next steps | Met; Windows not executed |

The initial release implemented the SQL pilot only; later releases expanded the research prototype.

## v0.2.0 — Versioned task contracts

| Acceptance criterion | Status |
|---|---|
| Explicit versioned public/private task models | Met; v0.2 introduced, v0.1 retained |
| Generation configuration and five JSON Schema exports | Met |
| Artifact refs, expected output, rubric, mutation lineage, provenance, split, resource budget and quality metadata | Met; generic schema shapes |
| Validation receipts with contract identity and check results | Met; 12 checks on v2 pilot |
| Strict rejection of invalid, missing/unknown fields and references | Met; targeted tests |
| Family-disjoint manifest validation | Met for supplied manifest, not global registry |
| Defined version/identity policy and non-destructive migration | Met; source data unchanged |
| Original 64 regression tests | Met |
| New schema tests | Met; 83 added, 147 cumulative passes |
| v2 correctness pilot | Met; 24/24 validated, 144/144 controls |
| v0.1/v0.2/migrated parity | Met; 24/24 configurations and 168/168 query comparisons |
| Documentation and fresh release | Met |

The generic schema supports six domain labels and multiple evaluator shapes. Only the
existing SQL pilot is executable; mutation, artifact execution, partial credit, training,
calibration, and the final dataset registry are not implemented here.

## v0.7.0 — Multi-domain task generation

| Component | Implemented and verified local scope | Deferred breadth |
|---|---|---|
| SQL task generator | 6 additional families (7 total with legacy), joins/CTEs/windows, reconciliation, duplicates and averages, independent expected rows | Additional complex SQL/database engines and calibration |
| Python software tasks | 5 function/module repair families, starter code, public cases, private references and hidden tests | Arbitrary multi-file repository, live REST/network, dependency/performance repair |
| Data engineering tasks | 5 record ETL/report families, dedup, versioned upsert, schema evolution, data quality and reconciliation output | Warehouse migrations, SQL lineage, large pipelines and dependency failure environments |
| Scoring | SQL exact/tolerant, structured JSON, executable per-case tests and partial credit, offline response contract; standalone file hash state | General file execution, real APIs, performance-weighted scoring, secure agent execution |
| Validation | 12 checks, deterministic regeneration, privacy structure, executable positive/negative controls, batch exact duplicates and quarantine, lexical overlap | General semantic/ambiguity/contamination models, expert review, robust anti-gaming |

### Acceptance of current release scope

- All prior 147 tests preserved and passing; 72 new tests, 219 cumulative.
- 128 catalog instances (16 families × 8 seeds), all validated and admitted; 304
  incorrect controls rejected; exact uniqueness and manifest verified.
- Original versioned SQL pilot 24/24; 168/168 cross-version query comparisons.
- Actual raw logs, independent oracles, test fixtures, validated dataset snapshot,
  documentation and reproducible commands included.
- Quarantine unit/integration controls inject rejected and duplicate cases; none of
  the valid final run were relabeled rejected to inflate counts.
- Trusted-only local Python execution, no claims of container isolation.

These components are implemented at the verified prototype scope above. More advanced
items from the original full specification remain tracked rather than being marked
as implemented. The project remains a local research pipeline, not an agent platform.

## v0.12.0 — Mutation, registry and agent runtime

| Component | Implemented and verified scope | Pending |
|---|---|---|
| mutation engine | 5 operators, deterministic lineage/replay, 63/63 derivatives accepted, 150 incorrect controls rejected | Learned mutations, expert realism |
| dataset registry | 2 local snapshots verified, 3 objects reused in version change, rollback, duplicate/split rejection | Semantic dedup, signed/distributed storage |
| isolated worker | Dockerfile, constrained command, timeout/output/cleanup simulation and fail-closed no-fallback | Real Docker test skipped (CLI absent); adversarial verification |
| baseline | Public-only 16-task pilot, 12 scored, 3 fully correct, 4 abstained, 0 blocked, trace reports | Broader agent loops and calibration |
| model adapters | OpenAI-compatible and Anthropic mock HTTP end-to-end, explicit consent, validated structured output, observed-use fields | Live credential-backed test and measured model metrics |

248 tests discovered: 247 passed, one skipped, zero failed. All 219 previous tests
retained. 63 children derive from 16 parent seeds; they are not independent benchmark
tasks. See reports/mutation-registry-experiment.json and docs/mutation-registry-and-agent-runtime.md.

## v0.19.0 — Agent evaluation and DevOps

| Component | Implemented and verified scope | Pending |
|---|---|---|
| trajectory | Bounded multi-step public action loop, SQL preview, virtual edit, Docker-only public test, ordered safe events; one-shot and multistep provider fixtures | Live multistep models, hard process-level caps |
| quality metrics | Structural diversity, entropy, exact/logical duplicates, TF-IDF, matched mutation diagnostics; optional external vectors/reviews | Actual semantic model embeddings, verified expert realism |
| calibration | Agent-specific observed levels, isotonic PAVA, Wilson descriptive intervals, leave-family-out Brier | True held-out generalization, all five populated levels, stable difficulty labels |
| failure intelligence | Deterministic evidence categories and human review overlay | Actual human causal review, robust reward-hacking analysis |
| experiment tracking | SQLite transaction/status/config/outcome records and digests, 84-entry verified source snapshot, 252 persisted evaluations | Distributed workers, resume interrupted runs |
| cross-model benchmark | Paired task membership, coverage/usage/cost accounting, per-agent calibration, family-cluster bootstrap; mock OpenAI/Anthropic integration | Real credential-backed cross-model results |
| DevOps | Five offline structured incident/task families, 40 accepted, 80 incorrect controls rejected | Live service/container failure environments |

Release test discovery: 308 tests, 307 passed, 1 live Docker skipped, 0 failed.
The benchmark is a deterministic policy comparison (not LLM performance): 84
tasks × 3 policies = 252 records. All 21 catalog families use four seeds.
The original legacy pilot is not in this experiment. See raw agent benchmark reports and
docs/agent-evaluation-and-benchmarking.md.

## v0.26.0 — Dataset quality and training

| Component | Verified implementation | Deferred evidence |
|---|---|---|
| document intelligence | Five text/CSV extraction, classification, version and reconciliation families, 40 admitted | PDF OCR, expert realism |
| AI engineering | Five offline retrieval/context/action routing/citation/schema repair families, 40 admitted | Live RAG and evaluated models |
| advanced mutation/composition | Three new operators (8 total), 14/15 accepted (1 no-op rejected), six composed JSON reports, two-parent canonical replay | Nested/more general composition |
| contamination | Exact/logical/whole-input/family/ancestry blockers; all 316 clean cross-split pairs pass, 4/4 injected blocked | Actual semantic embedding generation, external dataset search |
| reward hacking | 37 positives passed, 248/248 authored negative probes rejected (20 partial-credit rejections) | General adversarial red-teaming and live isolation |
| dataset feedback | Train-only snapshot 8 to 12 objects, 4 unique additions, 3 richer evaluator replacements, +6 hidden cases, validated version 1.1 | Actual agent/model improvement |
| LoRA | Split-safe SFT 16/6/10, actual factor-only CPU smoke, optional local PEFT + held-out evaluation implementation | PyTorch/Transformers/PEFT/local weights unavailable; no live LLM training |

Initial 80-root run retained in reports: 79 admitted, one exact public duplicate
quarantined (all 80 references and 160 wrong controls behaved as expected).
Added a second independently seeded valid record to the public AI schema case
before publishing the final release; 80/80 accepted. The explicit no-op
advanced permutation rejection is preserved as a valid negative outcome.
Cumulative: 248 root catalog tasks, 90 derivative/composed IDs, 24 earlier
legacy pilot tasks (362 total distinct IDs across releases, not independent workflows).
Full suite: 374 discovered, 373 passing, one optional Docker skipped.
See docs/dataset-quality-and-training.md.

## v0.35.0 — Research studies and dashboard

| Component | Objective and verified implementation | Deferred/external |
|---|---|---|
| curriculum | Equal-budget CPU softmax routing: three orders x five seeds, 16/6/10 split; mean heldout 100/100/96%; optional LoRA ordering | Actual LLM comparison |
| generalization | 16 distinct new-seed, 10 unseen-family, 10 paired tightened-budget tasks x 3 fixed controls = 108 executions; each scored 2/16,0/10,0/10 full passes | Novel environments and model generalization |
| ablations | 16 corrupt/valid pairs, 16 reseeds, 4 public-memorization probes; gate 0/16 corrupt admitted, full harness 0/4 shortcuts passed | LLM filtered/unfiltered comparison |
| dashboard | Responsive real data UI; Node DOM adapter against live HTTP, task inspect/export/generate successful | Visual/browser test blocked by missing Chromium |
| API/export | Loopback FastAPI, Bearer auth, structured errors, bounded SQLite job queue, registry, evaluation, six actual data formats and trajectory JSONL | Production deployment / model training via API |
| security/performance | 380 actual validations median 107.82 ms, p95 171.36 ms; auth, body limit, origin/host, retry and integrity controls; pip check passed | Docker isolation, external vulnerability scan, 10k scale |
| reproducibility | 380 catalog + 24 legacy tasks revalidated; 32 family representatives byte-identical; 414 tests, 413 passed, 1 skipped | Windows/CI and cross-runtime bytes |
| paper | Actual findings, limitations, 5 verified scholarly references, benchmark card, technical report and portfolio notes | Peer review |
| release preparation | Local development history retained, source archive, researcher archive, Git bundle and demo guide | No Git remote connected; actual GitHub push/tag publication pending |

The research platform is implemented at local prototype scope. The
cumulative data contains 404 distinct IDs, not independent workflows; 326 exact
public and 310 logical fingerprints in catalog. External acceptance and optional
live experiments remain open. See raw reports, final paper and known issues.

## v0.35.1 — hardening pass

Existing research features retained. Added 29 targeted regressions; final suite: 442 passed, zero failed and one optional live Docker skip. See docs/reliability-and-security-checks.md.
