# Technical questions and design discussion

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


## Versioned task contracts and migration

1. **Why distinguish task identity from dataset membership?** A task can occur in a
   new versioned dataset without changing its semantic identity. The pilot hashes
   generator, family, lineage, schema and budget; dataset version is separate metadata.
2. **How is a private evaluator bound to the public task?** Canonical JSON SHA-256
   plus matching task IDs. Validation recomputes the binding and supported task metadata,
   then executes the independent oracle check. Digests are not signatures.
3. **Why keep seeds private?** Public generation seeds expose reproducibility shortcuts.
   Agent-facing docs omit them, but the known source and family mean this pilot still
   cannot be treated as a hidden benchmark.
4. **What is a schema migration versus a generator change?** Migration preserves
   task artifacts and scoring while transforming metadata. A changed generator changes
   data/semantics and requires versioning and independent regression evidence.
5. **How did you prove migration compatibility?** Ran legacy, direct v2 and migrated
   v2 versions on 24 fixed configurations and seven query controls per configuration;
   all 168 paired comparisons matched. This is one-family evidence, not global proof.
6. **Why is validation a separate receipt?** A task cannot certify itself. Receipts
   record validator version, bound contract digests and observed check results.
7. **How do you avoid family leakage?** Reject family groups crossing splits within a
   supplied manifest; future work needs registry-level lineage and semantic contamination.
8. **What is not implemented yet?** Additional task families, mutation execution,
   arbitrary agent sandbox, LLM models and calibration/training research.

Resume-ready claim after personally reproducing and understanding the release:
"Extended a versioned synthetic task pipeline with strict public/private lifecycle
contracts, digest-bound validation receipts, non-destructive migration and split
invariants; verified 147 tests, 24 migrations and 168 cross-version query comparisons."


## Task generators and executable scoring

1. Explain why reference implementation and expected-result oracle must be independently
   derived, and demonstrate SQL reconciliation with missing and overpaid orders.
2. Show the Python pagination and inventory starters failing tests; explain partial
   credit as proportion of exact case passes and why it is not proof of generalization.
3. Explain incremental upsert tombstones and precedence for late-arriving records.
4. Demonstrate regenerated hash validation detecting a modified reference even if the
   attacker recomputes that file's manifest SHA-256.
5. Explain batch quarantine and why identical instruction templates can still have
   distinct instance content but do not constitute semantic diversity.
6. Distinguish trusted local Python subprocess from process/container isolation.
7. Explain why the 128 instances and 304 controls are descriptive correctness evidence,
   not an agent benchmark or a learning result.
8. Describe mutation invariants and container isolation steps that must occur before
   admitting autonomous agents.

Verified portfolio claim, after personally reproducing and understanding:
"Built a deterministic synthetic professional task pipeline with 17 executable task
families across SQL analytics, software repair and ETL; validated 128 new task
instances with 304 negative controls and 219 automated tests, including executable
oracles, schema binding and quarantine."
