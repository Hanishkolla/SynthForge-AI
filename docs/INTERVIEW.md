# Interview preparation — milestone 1

Be prepared to explain and reproduce the actual implementation.

1. **Why not rely on LLM-generated reference answers?** An independent executable oracle
   lets us establish correctness in a domain with exact ground truth; LLM judges may be
   noisy or share the generator's errors.
2. **How are tasks reproducible?** Seed, calendar configuration, family and versions define
   identity; CSV and database are derived from seeded records and manifests hash files.
3. **Why integer cents?** Avoid floating-point rounding and ambiguity in exact reconciliation.
4. **Why is a separate Python oracle valuable?** It computes the same business semantics
   with a different implementation. This reduces shared query mistakes but is not proof.
5. **What do negative controls demonstrate?** Specific omissions and incorrect aggregates
   are detected on every tested instance; they do not establish completeness of evaluation.
6. **How can two valid SQL solutions pass?** Scoring compares result schema, types and
   ordered rows rather than string matching candidate SQL.
7. **How do you prevent leakage?** Strict public/private data contracts and separate
   directories are implemented. True agent isolation, protected seeds, and family-disjoint
   evaluation are still required.
8. **Is the pilot a model benchmark?** No. It is a deterministic validation/scoring
   pilot with 24 seed configurations. No agent, LLM or model was evaluated.
9. **How would you test learnability?** Train comparable models on controlled datasets
   at equal sample/compute budgets and evaluate on held-out families before and after.
10. **What would be your next engineering step?** Full versioned task lifecycle schemas and
    invariant tests, then more task families, then mutation and secure agent execution.

Resume-ready claim (only after you run and understand it):
"Implemented a reproducible synthetic SQL task pilot with seeded artifacts, independent
executable ground truth, validation and read-only scoring; verified 24 task instances
and 144 positive/negative controls across 64 automated tests."
