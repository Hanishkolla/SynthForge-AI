# Known issues and follow-up

| Issue | Effect | Planned resolution |
|---|---|---|
| SQLite authorizer intentionally limited | Some valid SQL formulations outside allowed functions are rejected | Document allowlist, add reviewed safe capabilities |
| Same process as evaluator | Unsafe for untrusted OS-level agent actions | Isolated runner milestone |
| Known pilot family/generation source | v2 seed is private but pilot is not a secret benchmark | Family-disjoint held-out datasets and protected provenance |
| No reliable multi-worker write coordination | Concurrent outputs to same directory unsupported | Versioned task store and atomic registry |
| Rejected task remains on disk | Validation reports rejection; no automatic quarantine | Quarantine workflow milestone |
| Dependency/SQLite version differences | Logical task reproducibility more reliable than binary DB portability | Specify runtime image/lock and compatibility checks |
| No uncertainty estimates for deterministic pilot | Cannot generalize validation rate to unseen tasks | Predeclared samples and appropriate statistical evaluation |
| GitHub CI not actually run | Windows/Python 3.11 support unverified | Run matrix after pushing repository |

No unresolved failing tests were observed in the verified Linux run.

- Family-disjointness is checked only within a supplied manifest; no global semantic
  contamination detection or lineage graph verification is implemented.
- Other artifact oracle types, rubric modes, mutation history and quality metrics
  have schemas only; the pilot validator rejects unsupported execution metadata.
- Migration provenance is recorded from a validated source, not signed; keep the
  source bundle and rerun validation after any data modification.
