# Limitations

- Only monthly paid-region revenue analytics is implemented. Other five professional
  domains and additional SQL skills are future milestones.
- No real model calls, agent evaluation, model training, training gains, model comparison,
  leaderboard, calibrated difficulty, expert realism or semantic diversity analysis.
- No mutation engine, quarantine store, global dataset split registry or feedback loop. v0.2 only defines lineage contracts and within-manifest family split validation.
- No FastAPI service, frontend, Docker runner, PostgreSQL, Redis queue or deployment.
- Single-family seed reproducibility verified in one Linux Python/SQLite runtime; not a
  general cross-platform byte reproducibility proof. Windows setup and CI matrix are
  prepared but not executed.
- Local SQL validation/scoring is not secure execution of arbitrary untrusted code.
- The publicly known pilot seed/data family is not a true held-out evaluation dataset.
- No partial credit or general reward-hacking detection yet. Correctness means matching
  the specified output; shortcuts may pass.
- Realistic edge cases are designed by the developer; no domain expert review.
- 147 cumulative tests and 24 validated v2 task configurations are current verified achievements; 300 tests and 10,000 tasks
  remain development targets rather than claimed capability.

- v0.2 generic artifact oracles, hidden test references, partial-credit rubrics and
  six domain labels are schema capabilities, not implemented execution for those domains.
- The v0.2 migration is one-way for the original SQL family. Receipts and provenance
  digests are not authenticated certification or a substitute for stored source.
- The known public pilot source/seed strategy can be reconstructed even though the
  explicit seed is now private metadata. No true benchmark secrecy is claimed.
