# v0.35.1 — verified local hardening patch

- Corrected invalid canonical bundle indexing and false-success regeneration; added quarantine diagnostics and safe recovery.
- Strengthened prepared training prompt/target and source registry binding, strict JSON and UTF-8 handling, request bounds, trusted execution limits, exclusive workspace ownership and interrupted experiment recovery.
- Hardened dashboard connection, readiness and job states; added a local cross-platform launcher.
- 443 tests discovered: 442 passed, 0 failed, 1 skipped (live Docker). Actual dashboard HTTP smoke passed through a Node DOM adapter. See HARDENING.md and reports/hardening-v0.35.1-*.
- The original research corpus, results and paper remain historical v0.35.0 artifacts. External live Docker, full browser visuals, actual model training, Windows/remote CI and security audit remain pending.

# v0.35.0 — final local research release

## Verified

- Six domains; 31 directly generated catalog families plus the derived report pair and original SQL pilot.
- 380 catalog + 24 legacy task IDs revalidated; 326 distinct public / 310 logical catalog fingerprints.
- 414 automated tests discovered; 413 passed, zero failed, one real Docker test skipped.
- 32/32 representative catalog family bundles re-materialized byte-identically in the same runtime.
- 108 new executable policy evaluations; 15 equal-budget CPU routing replicates; matched validation, mutation and hidden-case ablations.
- Local FastAPI and dashboard JavaScript tested against real HTTP through Node DOM adapter. Auth, schema, jobs, export and artifact retrieval regression tests passed.
- JSON, JSONL, CSV, Parquet, Hugging Face-style JSONL, public instruction prompts and trajectory export.
- Research paper, benchmark and dataset cards, reproducible experiment evidence, portfolio/interview and demo guide.

## Pending external evidence

No working Docker CLI, live model provider credentials, local model weights or actual Chromium executable; optional live isolation, LLM training, visual-browser check and real model generalization were not performed. Expert realism, external semantic contamination, vulnerability advisory scan, Windows/CI and 10,000-task scalability remain unverified. Source is prepared and locally tagged; there is no connected GitHub remote. Publish only source and public exports if evaluation confidentiality matters.

## Installation

See docs/FINAL_RELEASE.md. The source archive includes a Git bundle in
release/ for preserving local milestone commits and tag. The researcher archive
must be extracted separately as a sibling directory. The editable paper is
docs/RESEARCH_PAPER.md; a rendered PDF is separately provided.

## Release checklist

- [x] Local milestone commits and release notes
- [x] Full regression and actual experiment records
- [x] Revalidated researcher archive and public exports
- [x] GitHub-ready source and local release tag/bundle
- [x] Demo, benchmark, paper, portfolio guidance
- [ ] Real-browser visual review on a Chromium-capable host
- [ ] Push to authorized GitHub repository and run remote CI
- [ ] Live Docker verification, provider and LLM research execution
