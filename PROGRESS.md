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

Scope completion does not mean the final product is complete. All later milestones
remain planned. Tests and pilot artifacts reside in reports/; they must be regenerated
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

## Next acceptance criteria (M2)

Versioned Pydantic public/private contracts and JSON Schemas should encode the additional
task lifecycle fields (artifacts, rubric, lineage, validation, split, provenance, resource
budget). Reject missing/invalid fields with meaningful errors. Explicitly define schema
and generator version semantics, compatibility/migration and no answer leakage. Preserve
the pilot end-to-end, add targeted tests and rerun regression. Do not claim later features.

## Suggested milestone commit

`feat: implement verified offline synthetic SQL task pilot`
