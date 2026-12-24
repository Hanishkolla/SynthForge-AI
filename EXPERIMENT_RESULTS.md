# Observed experimental results

## Milestone 1: pilot correctness controls

Executed in the Linux workspace on 2026-12-24. See `reports/environment.json`, raw JSON
`reports/milestone1-pilot.json` and the automated test log.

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

The results meet the predeclared milestone 1 acceptance criteria for the chosen controls.
They demonstrate executable oracle agreement and detection of the tested errors, not
human-level realism, reward-hacking immunity, model capability, hidden benchmark scores
or evidence that synthetic tasks improve model training.

No additional experiment (mutation, LLM generation, calibration, training, generalization,
or ablation) has been executed. No statistical significance, confidence intervals or model
comparisons are claimed for this deterministic convenience sample.


## Milestone 2: v0.2 correctness and migration parity

Executed on the same Linux runtime on 2026-12-24. Raw artifacts:
`reports/milestone2-tests.txt`, `reports/milestone2-pilot.json`,
`reports/milestone2-compatibility.json`, `reports/milestone2-dataset-manifest.json`,
and `reports/milestone2-validation-receipts/`.

| Measurement | Actual |
|---|---:|
| Automated tests passed / failed / skipped | 147 / 0 / 0 |
| Original M1 tests retained and passing | 64 |
| New M2 tests | 83 |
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
