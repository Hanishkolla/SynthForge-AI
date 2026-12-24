# Known issues and follow-up — current release

| Issue | Effect | Follow-up |
|---|---|---|
| Local trusted Python has same-user access | Not safe for arbitrary agent code | Docker/non-root isolation, resource and egress gates |
| Trusted host subprocess execution | POSIX process groups are terminated on timeout; Windows descendant behavior remains unverified. Host execution is not a sandbox. | Container lifecycle controls for untrusted execution |
| Function/module-level code tasks | Limited professional realism | Repository fixtures, dependency and integration tests |
| Open procedural templates/seeds | Not a secret benchmark | Family-disjoint held-out families, protected private data |
| SQLite binary artifact equality | Same-runtime reproduction tested; cross-version bytes may differ | Versioned runtime images and logical portability |
| Exact content signatures and lexical proxy | Not global semantic dedup | Dataset registry, lineage-aware and semantic contamination checks |
| Case-based partial score | Shortcut answers may receive points | Counterfactual cases, metamorphic and adversarial evaluation |
| Unmeasured realism/learnability | No model or expert metric claims | Model experiments and expert rubric |
| CI matrix not executed | Windows/Python 3.11 unverified | Run after GitHub push |

v0.35.1: 442 tests passed, zero failed, one live-Docker skip. See docs/reliability-and-security-checks.md for patch evidence. An initial duplicate and one no-op mutation were correctly rejected in the dataset quality study; see prior reports.

| Final release issue | Follow-up |
|---|---|
| Chromium launch wrapper present but executable missing | Run scripts/dashboard_smoke.py on a host with real Chromium; Node adapter and HTTP API passed, visual UI not verified |
| No live model weights or PEFT installed | Run optional training and actual held-out model evaluations |
| Dependency vulnerability scan unavailable | Run GitHub Actions pip-audit; local pip check confirms consistency only |
| No external GitHub remote | User creates a repository and pushes local Git bundle or extracted source |
| Single-process local authenticated API | Do not expose publicly; concurrency, TLS, process isolation and externally verified security required for production |
| 404 correlated IDs, 326 public and 310 logical fingerprints in catalog | Use separate audited splits; do not treat cumulative collection as independent workflows |
