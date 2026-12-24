# Limitations — v0.26.0

- 32 directly generated families across six professional domains plus one composed report family. Document tasks use synthetic text/CSV (no OCR); AI tasks are offline fixture analysis, not live RAG. DevOps tasks are offline reports.
- 31 catalog families with eight seeds each are a small procedural convenience sample.
  Similar templates and public generator source mean no hidden professional benchmark.
  No verified expert realism validation or generated semantic embeddings. Exploratory agent-specific calibration uses observed outcomes, not universal difficulty levels.
- Software repairs are function/module-level with public examples and hidden tests.
  Arbitrary repository-level multi-file fixes, real REST networks, dependency conflicts,
  performance optimization tasks and codebase-wide changes are not covered.
- Data engineering covers record-based ETL, dedup, versions, schema evolution, quality,
  reconciliation. No warehouse migration, PySpark, arbitrary pipeline dependency or
  SQL lineage execution yet.
- Read-only SQLite and trusted Python subprocess are not hardened OS sandboxes. Do not
  supply untrusted agent Python. No enforced memory/CPU/egress/token caps or hard
  process-tree isolation; subprocess timeout limits only the direct process.
- General scoring supports exact SQL with numeric tolerance, strict JSON, partial-credit
  Python cases, offline API response contracts, and standalone exact file-state utility.
  Performance-weighted scoring and broad reward-hacking immunity are not claimed.
- Checks verify deterministic registered templates, not arbitrary natural-language
  ambiguity, external dependencies, expert validity or malicious user-created DBs.
  Canonical regeneration uses the same runtime, not cross-platform binary equivalence.
- Batch admission and the single-writer local registry reject exact and order-insensitive SQL structural duplicates inside snapshots; semantic/cross-family contamination remains unmeasured.
- Eight mutation operators, two-parent composition and train-only dataset feedback are implemented; no trained-model improvement or robust independent external benchmark. Repeated templates are not independent workflows.
- Public-only traces and provider interfaces exist; no live model calls, training, learning claims, leaderboard, deployment, REST API/dashboard, Redis or distributed evaluation. Docker execution remains live-unverified.
- 373 passing tests and one skipped Docker test, 248 accepted root catalog instances, 90 validated derived/composed task IDs and 24 earlier legacy pilot tasks. 10,000 validated tasks remain a target.
- Windows and Python 3.11 are CI targets; only the Linux 3.12 environment has been
  executed. GitHub Actions has not run in this workspace.

- The agent benchmark evaluates deterministic policies only; provider paths are mock-tested.
  Some policies abstain systematically by family, so conditional score averages
  can be misleading unless accompanied by attempt and coverage denominators.
- TF-IDF is lexical similarity, not semantic diversity. Human review and external
  embeddings are optional inputs, not observed evidence in the release.
- Calibration uses full-pass/noncompletion labels for one policy at a time. Some
  levels have no observations, and family-level correlations limit interpretation.
- The action-loop deadline is cooperative between adapter calls, not a hard
  timeout for arbitrary plugin code. Requested model output token caps are reserved;
  input token limits are approximated by prompt bytes. Usage omitted by a provider
  is not invented. Cost estimates require supplied rates and are not invoices.
- SQLite tracking is local and checksum-bound, not signed, distributed or
  proof against malicious modification of the database and checksums together.

- Contamination audit covers observed canonical tasks and known lineage, exact
  fingerprints, complete input artifact equality and lexical proxies; no
  guarantee of semantic novelty or absence of external data contamination.
- Reward probes are authored controls, not comprehensive reward-hacking attacks.
  Exact oracle answers are accepted by construction; scoring cannot prove reasoning.
- Improvement changes dataset coverage (8 to 12 train objects) and hidden-case
  breadth, not model performance. The baseline's full-pass count stayed one.
- SFT split registry has 16/6/10 tasks with no evaluation targets in prepared
  JSONL, but shared public templates/source code mean it is not a secret
  generalization benchmark. Checksums detect accidental corruption, not
  deliberate rewrites. Only user-provided trusted local model weights are allowed.
- CPU smoke is real rank-factor training on synthetic linear targets only.
  Optional PEFT causal-LM train/eval paths are not executed; dependencies and
  weights unavailable. No LLM loss, checkpoint, or downstream improvement claimed.

## Final release additions

The final 404 distinct task IDs include related variants and 24 legacy IDs. The
380 catalog IDs yield 326 unique public content and 310 logical fingerprints.
Do not train/evaluate on the cumulative collection as one split. The 16/6/10
split example is separate. The CPU routing curriculum proxy is not task solving
and random order tied the easy-to-hard schedule. Handwritten policy held-out
full pass was zero; budget comparison is at a performance floor. Ablations use
authored controls, not natural error frequencies or actual model training.
The API is local single-worker only. The Node client adapter and HTTP tests
passed, but actual browser rendering could not run (Chromium binary missing).
Dependency consistency passed; advisory scan not run. Docker, live providers,
actual model fine-tuning, expert review, unseen environments and GitHub remote
publication are not verified. 10,000-task capacity remains a target.
