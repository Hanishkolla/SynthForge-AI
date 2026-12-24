# Observed experimental results

Report filenames follow their research topic. Original report bodies and test logs are historical records and retain the original identifiers. New runs use descriptive experiment identifiers.

## SQL pilot correctness controls

Executed in the Linux workspace on 2026-12-24. See `reports/environment.json`, raw JSON
`reports/sql-pilot-correctness.json` and the automated test log.

| Measurement | Actual count |
|---|---:|
| Generated configurations | 24 |
| Accepted by validator | 24 |
| Reference solutions accepted | 24 |
| Alternative CTE accepted | 24 |
| Missing status filter rejected | 24 |
| Missing date filter rejected | 24 |
| DISTINCT amount error rejected | 24 |
| Descending sort rejected | 24 |
| Destructive statement rejected | 24 |
| Control outcomes matching expected | 144 / 144 |
| Automated tests passed / failed / skipped | 64 / 0 / 0 |

The pilot wall-clock time was approximately 0.254 seconds on this workspace, covering
generation, validation, reference evaluation and six controls per task, not a scale
benchmark. Timing varies with runtime and filesystem. Test time was approximately 0.124 s.
Use recorded raw reports rather than these rounded durations for exact values.

### Reproduction

```bash
python -m synthforge pilot --count 24 --output runs/reproduced
python -m unittest discover -s tests -v
```

Compare `runs/reproduced/report.json` with the checked-in raw JSON. Ignore elapsed timing
when testing repeatability. Different Python/SQLite implementations may affect raw artifact
bytes; inspect logical validation results. The fixed configurations and comparison rules are
defined by the package rather than an external dataset.

### Interpretation

The results meet the predeclared pilot acceptance criteria for the chosen controls.
They demonstrate executable oracle agreement and detection of the tested errors, not
human-level realism, reward-hacking immunity, model capability, hidden benchmark scores
or evidence that synthetic tasks improve model training.

No additional experiment (mutation, LLM generation, calibration, training, generalization,
or ablation) has been executed. No statistical significance, confidence intervals or model
comparisons are claimed for this deterministic convenience sample.


## Schema v0.2 correctness and migration parity

Executed on the same Linux runtime on 2026-12-24. Raw artifacts:
`reports/schema-v2-tests.txt`, `reports/schema-v2-pilot.json`,
`reports/schema-v2-compatibility.json`, `reports/schema-v2-dataset-manifest.json`,
and `reports/schema-v2-validation-receipts/`.

| Measurement | Actual |
|---|---:|
| Automated tests passed / failed / skipped | 147 / 0 / 0 |
| Original pilot tests retained and passing | 64 |
| New schema tests | 83 |
| Current v2 pilot configurations validated | 24 / 24 |
| Reference SQL correct | 24 / 24 |
| Positive/negative controls matched | 144 / 144 |
| Compatibility configurations (legacy, direct v2, migrated v2 all valid) | 24 / 24 |
| All three public input artifact bytes identical | 24 / 24 |
| Direct v2 and migrated v2 task IDs identical | 24 / 24 |
| Direct v2 and migrated v2 public contracts identical | 24 / 24 |
| Reference and control query comparisons matching all three variants and expected result | 168 / 168 |

For the migration experiment, each of 24 seeds (same three calendar-month cycle)
was generated as v0.1 and direct v0.2, then migrated from validated v0.1.
Each of seven candidate queries (reference and six controls) was scored across all
three variants. A comparison passes only if all three score objects agree and
the observed pass/fail matches the predeclared expected outcome. That yields 168
paired comparisons, not 168 independent model evaluations or 168 unique tasks.
The compatibility report stores each comparison. Runtime: approximately 0.886 s
for migration parity and 0.473 s for the v2 correctness pilot (not throughput
benchmarks; timing depends on local hardware/filesystem). 147 tests ran in about
0.595 s on this run.

The v2 test suite includes strict field constraints, safe paths, manifest family
leakage detection, pair binding, source-preserving migration, false metric claim
rejection, altered metadata, receipt status consistency and configurable SQL
query bounds, as well as all previously verified controls. The pilot exported
24 accepted validation receipts, and a 24-entry pilot manifest passed the
manifest structural/split check. Legacy schema exports were byte-identical to
the prior checked-in exports.

Reproduce:
```bash
python -m unittest discover -s tests -v
python -m synthforge pilot --count 24 --output runs/pilot-v2
python -m synthforge compatibility --count 24 --output runs/compatibility-v2
python -m synthforge validate-manifest runs/pilot-v2/dataset-manifest.json
```

**Interpretation:** the deterministic convenience sample verifies migration
preservation of artifacts, identity and tested scoring outcomes in one runtime.
No statistical significance, independent expert realism, agent/model success,
learnability, training improvement, or cross-family generalization is claimed.

## Multicategory catalog correctness and regression

Executed on the same Linux workspace. Raw files: reports/catalog-validation-tests.txt,
reports/catalog-validation-results.json, reports/catalog-validation-dataset-manifest.json,
reports/catalog-validation-legacy-regression.json, reports/catalog-validation-compatibility-regression.json.
The actual 128-task snapshot is delivered separately with 128 validation receipts.

| Measurement | Observed |
|---|---:|
| Automated tests passed / failed / skipped | 219 / 0 / 0 |
| Previous pilot and schema tests retained | 147 |
| New catalog automated tests | 72 |
| New executable families | 16 |
| Catalog instances generated/validated/admitted | 128 / 128 / 128 |
| SQL analytics instances | 48 |
| Software repair instances | 40 |
| Data engineering instances | 40 |
| Executable reference passes | 128/128 |
| Known incorrect controls rejected | 304/304 |
| Quarantined/duplicate generated instances | 0 / 0 |
| Unique exact content signatures | 128 |
| Unique normalized instruction templates | 16 |
| Identical-instruction pairs | 448 |
| Cross-family token Jaccard >= 0.85 pairs | 0 |
| Original SQL pilot accepted | 24/24 |
| Original pilot incorrect/positive controls as expected | 144/144 |
| Legacy/direct/migrated comparisons matched | 168/168 |

The 304 controls consist of 144 SQL checks (48 instances × two family-specific
wrong queries and one destructive query), and 160 code/JSON checks (80 instances
× buggy starter plus constant-public-answer/empty report). Controls are designed
mistakes, not arbitrary adversarial model submissions. The full current
catalog took about 11.419 s on this workspace; test run about 3.619 s. Timings
are local observations not scalability measurements. Difficulty levels 2 and 3
occur equally (64 each) as designer heuristics, not empirically calibrated difficulty.
Automatic quarantine was independently verified by injecting an invalid
validation outcome and forced duplicate fingerprint in tests; no invalid generated
instance was falsely reported or manufactured in the final dataset.

Reproduce on a trusted laptop:
```bash
python -m unittest discover -s tests -v
python -m synthforge suite --count-per-family 8 --output runs/catalog
python -m synthforge validate-manifest runs/catalog/dataset-manifest.json
python -m synthforge pilot --count 24 --output runs/legacy
python -m synthforge compatibility --count 24 --output runs/compatibility
```

Interpretation: the sample establishes reproducible family-specific correctness,
reference/negative-control behavior, dataset admission invariants and backward
compatibility. It does not justify confidence intervals for arbitrary professional
tasks or model performance, because tasks share templates and deliberate fixtures.
No claims of statistical significance, agent performance, expert realism, semantic
deduplication, or training improvements.

## Mutation, registry and baseline experiment
On the verified Linux/Python 3.12 environment, 63/63 mutations passed canonical
replay and reference/negative-control validation: 16 reseeds, 16 context, 16 tightened
budgets, 6 SQL row reorderings, and 9 hidden-case expansions. 150 incorrect controls
were rejected. Two four-entry registry snapshots were verified; 3 objects reused,
5 total stored, HEAD rolled back to 1.0. Deterministic baseline: 16 attempted,
12 scored, 3 fully correct, 4 abstained, 59.44% mean partial score among scored
tasks and 18.75% full-pass fraction across all attempted tasks. This is not model
accuracy. 247 tests passed, 1 skipped; Docker CLI absent. Mock provider fixtures
only, zero real provider API calls. Raw results: reports/mutation-registry-experiment.json.

## Agent evaluation and DevOps experiment (v0.19.0)

- 308 tests discovered: 307 passed, zero failed, one optional live Docker skipped.
- 40/40 new DevOps tasks accepted (5 families × 8 seeds), all reference outputs
  correct, 80/80 incorrect controls rejected. Cumulative roots: 168 catalog tasks
  plus separately executed 24 legacy pilot tasks; 63 validated derivatives from the mutation study.
- Verified local snapshot 0.19.0: 84 accepted objects (4 per 21 catalog families).
  24 analytics, 20 software, 20 data engineering, 20 DevOps. Balanced family
  entropy 4.3923 bits; 3 structural signatures under declared artifact/output/tool
  representation. Lexical TF-IDF evaluated all 3,486 pairs: 126 near pairs at
  cosine >= 0.9, zero cross-family near pairs at that threshold. This is not
  proof of semantic uniqueness or contamination absence.
- Matched 63 parent/child mutations in a shared lexical space: reseed changed
  16/16 logical signatures; shuffle changed 6/6 exact but 0/6 logical
  signatures; context mutation changed lexical context (mean distance 0.1346)
  but 0/16 exact signatures; case expansion and budget tightening left public
  signatures unchanged. Root+variant convenience sample shows 41 exact and
  47 logical duplicate excess entries out of 79. Do not count derivatives as
  independent new tasks or infer semantic novelty.
- 252 actual evaluation outcomes in one complete SQLite experiment. All policies
  used identical snapshot membership (84 each). No live models were evaluated:

| Hand-authored control | Fully correct / attempted | Scored | Abstained | Mean partial score, scored only |
|---|---:|---:|---:|---:|
| Public rules v1 | 12/84 | 48 | 36 | 0.5986 |
| SQL preview v1 | 16/84 | 16 | 68 | 1.0 |
| DevOps rules v1 | 12/84 | 12 | 72 | 1.0 |

The conditional means of 1.0 simply indicate that these narrow policies
abstain outside their authored rules. Full-pass fractions are 14.29%, 19.05%,
and 14.29% respectively. Failure observations: 176 incomplete/abstentions,
36 executable case failures, 40 successes across all policy attempts.
Leave-family-out Brier scores: public 0.1340 vs constant 0.1350, SQL 0.1810 vs
constant 0.1700, DevOps 0.1448 vs constant 0.1350. Calibration does not clearly
generalize better than a constant rate across controls and labels remain
heuristic. No learnability or training improvement is inferred.

Evidence: reports/agent-benchmark-summary.json, agent-benchmark-results.json,
agent-benchmark-quality-metrics.json, agent-benchmark-mutation-metrics.json,
agent-benchmark-tracked-experiment.json, agent-benchmark-devops.json, and test log.
The separate data/results package contains the SQLite store and verified
snapshot. Mock cross-provider and multistep fixtures are exercised in the test
suite only. No real LLM API calls, expert reviews, generated semantic embeddings
or live infrastructure runs. Docker CLI and security verification remain pending.

## Dataset quality and training experiments (v0.26.0)

The verified local release is recorded in `reports/dataset-quality-summary.json`.
80 new roots were admitted after oracle validation; 160 incorrect controls
were rejected. The initial run quarantined a duplicated public example, which
was corrected and rerun. The initial report is preserved. Fourteen of fifteen
advanced mutations and all six compositions were admitted; one no-op permutation
was rejected. The split registry contains 32 tasks, with all 316 cross-split
pairs checked and no flags or blockers. Four intentionally injected cross-split
pairs were blocked. The reward test accepted all 37 positive controls and
rejected all 248 incorrect probes (20 earned partial credit). The train-only
feedback experiment added four unique tasks and replaced three with stronger
hidden cases, but did not demonstrate improved baseline performance. SFT exports
contain 16 train, 6 validation and 10 unlabeled evaluation records. The real
linear low-rank smoke optimization reduced validation MSE from 0.281835 to
0.017655 in 120 steps with the frozen base unchanged. This was not LLM training.
No live provider, Docker, or LLM fine-tuning run occurred. Full test suite:
374 discovered, 373 passed, one Docker-dependent skip.

## Curriculum, generalization and ablation experiments

See reports/research-release-* for exact raw data. Curriculum: 5 seeds x 3 schedules
x 80 updates, with 16 train, 6 validation, 10 held-out routing examples;
random and easy-to-hard 100%, reverse 96% mean held-out accuracy. This is a
routing classification proxy, not model task solving. Generalization: three
fixed policies on 16 seen-family distinct seed, 10 unseen-family and 10
paired tighter-budget tasks; each 2/16, 0/10, 0/10 full passes. Ablation:
16 deliberately corrupted artifacts all caught by canonical gate, public-only
memorization 4/4 vs full harness 0/4, 16/16 reseed mutations novel relative to
parents. Revalidated 380 catalog IDs and 24 legacy bundles, 32/32 representative
family byte-identical replays, median 107.82 ms / p95 171.36 ms catalog validation.
All six public formats roundtripped or checksum-verified. 108 trajectory records.
Final full discovery: 414 tests, 413 passed, one Docker skip, zero failed.
No live LLM/provider, Docker, expert reviews or visual browser verification.
