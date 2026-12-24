# Development progress

## Milestone 1: requirements, research questions and repository structure — complete (local scope)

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
| Windows/Linux commands, limitations and next milestone | Met; Windows not executed |

Scope completion does not mean the final product is complete. Milestone 2 below is now complete; later milestones remain planned. Tests and pilot artifacts reside in reports/; they must be regenerated
rather than guessed after changes.

## Roadmap (from original 35-milestone plan)

- M2: Complete versioned task schema/configuration.
- M3: Expand SQL synthetic task generator.
- M4–5: Software engineering and data engineering generators.
- M6–9: General scoring, validation, mutation, dataset versioning/deduplication.
- M10–13: Docker environments, baseline, provider adapters, agent traces.
- M14–18: Diversity/realism metrics, difficulty calibration, failure intelligence,
  experiment tracking and cross-model benchmarking.
- M19–21: DevOps, document intelligence and AI engineering task generators.
- M22–25: Composition, contamination, reward hacking, controlled dataset improvement.
- M26–29: Optional LoRA, curriculum, generalization and ablations.
- M30–31: Dashboard, API completion and dataset exports.
- M32–35: Security/performance, full regression, technical paper, GitHub release/demo.

## Milestone 2: core task schema and configuration — complete (local scope)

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
| New M2 tests | Met; 83 added, 147 cumulative passes |
| v2 correctness pilot | Met; 24/24 validated, 144/144 controls |
| v0.1/v0.2/migrated parity | Met; 24/24 configurations and 168/168 query comparisons |
| Documentation and fresh release | Met |

The generic schema supports six domain labels and multiple evaluator shapes. Only the
existing SQL pilot is executable; mutation, artifact execution, partial credit, training,
calibration, and the final dataset registry are not implemented here.

## Next acceptance criteria (M3)

Expand deterministic SQL generation to several distinct professional analytics task
families, with reusable generator registry, domain-specific edge cases, independent
Python ground truth, safe executable SQL evaluation, meaningful negative controls, batch
configuration and per-family reports. Keep both schema versions working for the original
pilot; run all regression tests and report actual new task-family results.

## Suggested milestone commit

`feat: add versioned lifecycle contracts, migration and validation receipts`
