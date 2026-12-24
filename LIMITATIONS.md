# Limitations

- Only monthly paid-region revenue analytics is implemented. Other five professional
  domains and additional SQL skills are future milestones.
- No real model calls, agent evaluation, model training, training gains, model comparison,
  leaderboard, calibrated difficulty, expert realism or semantic diversity analysis.
- No mutation engine, quarantine store, dataset split manager or feedback loop.
- No FastAPI service, frontend, Docker runner, PostgreSQL, Redis queue or deployment.
- Single-family seed reproducibility verified in one Linux Python/SQLite runtime; not a
  general cross-platform byte reproducibility proof. Windows setup and CI matrix are
  prepared but not executed.
- Local SQL validation/scoring is not secure execution of arbitrary untrusted code.
- The publicly known pilot seed/data family is not a true held-out evaluation dataset.
- No partial credit or general reward-hacking detection yet. Correctness means matching
  the specified output; shortcuts may pass.
- Realistic edge cases are designed by the developer; no domain expert review.
- 64 tests and 24 tasks are current verified achievements; 300 tests and 10,000 tasks
  remain development targets rather than claimed capability.
