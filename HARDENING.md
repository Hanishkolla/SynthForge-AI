# Hardening release v0.35.1

This patch preserves the 35 implemented research milestones and original research
evidence. It is a local research-prototype patch, not a production certification.

## Fixed and covered by targeted regressions

- Invalid canonical bundles had been indexed and could cause generation to report
  success while inspection remained unusable. Startup now independently validates
  cached and source bundles; corrupted entries are excluded, diagnostics are
  exposed, and regeneration validates the replacement before reporting success.
- A prepared training row could contain a held-out prompt while passing an updated
  file checksum. The loader now binds embedded contracts, IDs, artifact hashes and
  split metadata. Optional real model training and evaluation additionally require
  independent source-registry verification of exact prompts and labels.
- Strict JSON rejects duplicate keys, invalid Unicode and nonfinite numbers.
  API bounds check content length, body size, authentication, frame count and
  timeout; report errors are surfaced without returning unsafe diagnostic data.
- A workspace now has exclusive process ownership; interrupted running experiments
  are marked failed and persistent job handling recovers rather than silently
  claiming completion.
- SQL result sizes, execution time and output bounds are checked; trusted Python
  output is bounded, with POSIX subprocess group termination on timeout. Trusted
  local execution is not isolation.
- Dashboard resets disconnected/stale states, prevents invalid concurrent actions,
  surfaces rejection/readiness diagnostics and provides clearer retry behavior.
- Local launcher finds the included dataset, generates a fresh token and prints
  its local URL. It does not expose the service publicly.

## Verification

- Full regression suite: 443 tests discovered; 442 passed, zero failed, one skipped
  (live Docker worker unavailable), including all 29 new hardening tests.
- Live local server validated 380 catalog task bundles; no rejected bundles. All 24 legacy v2 bundles also revalidated. The original 16 train, 6 validation and 10 public evaluation rows were verified against the independent v0.26.0 registry.
- Local dependency consistency check and wheel build passed; packaged dashboard assets verified.
- Actual HTTP dashboard JavaScript smoke with a Node DOM adapter passed connection,
  listing, inspection, selection, report retrieval, export and generation.
- See reports/hardening-v0.35.1-* for measured evidence. The original v0.35 research
  paper/data/report files are retained without changing study outcomes.

## What remains unverified

Live Docker isolation, real browser visual layout, Windows behavior and remote CI,
advisory vulnerability scan, external model evaluation/fine-tuning and domain
expert review remain unverified. Local dependency consistency is not a security
scan. Protect the researcher-only archive and use public-only exports for agents.
No test suite can establish that absolutely no defects exist.
