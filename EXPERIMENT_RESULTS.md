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
