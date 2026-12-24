# Task catalog and execution guide — v0.26.0

All new catalog tasks use schema v0.2. The original SQL pilot supports v0.1 and v0.2.
Use `synthforge catalog` to list implemented families.

| Family | Domain | Workflow | Submission |
|---|---|---|---|
| analytics.monthly_paid_revenue | Analytics | Month paid revenue by region (legacy) | SQL |
| analytics.customer_segments | Analytics | CTE, left join, conditional segmentation | SQL |
| analytics.ranked_orders | Analytics | ROW_NUMBER, per-customer top two with deterministic ties | SQL |
| analytics.payment_reconciliation | Analytics | Multi-payment aggregation, missing and overpaid payments | SQL |
| analytics.duplicate_events | Analytics | Composite-key grouping and duplicate detection | SQL |
| analytics.running_revenue | Analytics | CTE daily aggregation and cumulative window | SQL |
| analytics.regional_average | Analytics | Multi-table joins, average with numerical tolerance | SQL |
| software.discount_rounding | Software | Integer-cent discount bug and rounding boundaries | Python |
| software.pagination | Software | Off-by-one and partial-page behavior | Python |
| software.inventory_reservation | Software | Atomic reservation and repeated SKU demand | Python |
| software.api_response | Software | Pure request handler status/body validation | Python |
| software.event_idempotency | Software | First event ID wins, signed deltas | Python |
| data.latest_record_dedup | Data engineering | Latest timestamp and ingestion tie-break | Python |
| data.incremental_upsert | Data engineering | Version-aware upserts, late updates, tombstones | Python |
| data.schema_evolution | Data engineering | Versioned source normalization, reject invalid amounts | Python |
| data.quality_quarantine | Data engineering | Missing, invalid price, duplicate row rejection | Python |
| data.reconciliation_report | Data engineering | File-based signed ledger differences | JSON |
| devops.dependency_impact | DevOps | Transitive dependency incident impact | JSON |
| devops.telemetry_regression | DevOps | Nearest-rank p95 and error-rate regression | JSON |
| devops.deployment_audit | DevOps | Replicas, immutable tags, probe ports, memory limits | JSON |
| devops.circuit_breaker | DevOps | Closed/open/half-open replay and exact cooldown | JSON |
| devops.resource_pressure | DevOps | Sustained CPU/memory saturation, reject isolated spikes | JSON |
| document.invoice_extract | Document | Multi-layout invoice fields and discrepancy | JSON |
| document.table_normalization | Document | CSV/pipe mixed table aggregation | JSON |
| document.purchase_reconciliation | Document | PO and goods receipt discrepancies | JSON |
| document.classification | Document | Header-based classification precedence | JSON |
| document.policy_version | Document | Highest approved revision, deterministic tie break | JSON |
| ai.retrieval_ranking | AI engineering | Exact lexical passage ranking | JSON |
| ai.context_budget | AI engineering | Budget-constrained context pack | JSON |
| ai.tool_routing | AI engineering | Offline permission-aware tool routing | JSON |
| ai.citation_audit | AI engineering | Structured claims and evidence | JSON |
| ai.structured_response | AI engineering | Repair strict model response validator | Python |
| composition.report_pair | Composite (AI domain) | Two validated JSON parents; generate with compose, not root suite | JSON |

## Task bundle

SQL public files include schema.json (since introspection is restricted during scoring),
a synthetic SQLite DB, CSV exports and task.json. The private evaluator contains a
reference query and independently computed expected rows; negative query controls
are private.

For Python repairs, public/solution.py contains buggy local source and public_cases.json
and test_public.py contain visible examples. Private/reference.py, hidden_cases.json,
harness.json and evaluator.json remain researcher-only. Run the public tests from the
public directory with `python -m unittest test_public.py`; the starter is intentionally
incorrect and the visible examples may or may not catch the bug. Repair a copy rather
than editing the validated bundle. The scorer checks the immutable original task bundle
before running a candidate. For the JSON report family, input.json is public but
expected_output.json remains private.

The current code tasks are function/module-level, not arbitrary multi-file repositories,
real network APIs, general dependency conflicts, or build systems. The data transformation
tasks are small JSON-record ETL workflows, not PySpark/warehouse execution yet.

## Scoring

- SQL: exact columns, order, types and rows; numerical average compares numeric result
  with 1e-9 absolute/relative tolerance. The trusted table allowlist is derived from
  the generator, never from candidate metadata. SQL is restricted to read-only query
  access, approved functions, bounded result size and progress timeout.
- Python: each public/hidden case is independently scored 1 or 0 against expected JSON.
  Partial score = passed cases / total; all cases required for overall success. The
  worker receives input cases only, not expected outputs. Output comparison is strict
  on JSON structure and primitive types; dictionary key order is not significant.
- JSON report: exact structured output, with duplicate keys and nonfinite input rejected.
- Exact output file-state comparison utility verifies expected path/hash entries and
  rejects unexpected files/links. It has unit tests; no catalog family currently uses
  it as its primary scorer.
- API response contract: pure function status/body outputs, not a live HTTP service.
- No performance-weighted reward, OS sandbox, LLM judge or model-facing tool server.

**Do not execute untrusted code.** Python uses a fresh local subprocess and nominal
three-second timeout, not container isolation. It can still read same-user filesystem
and network; a malicious candidate can inspect the process or launch children. Only
generator-owned source and explicitly trusted, researcher-authored local submissions
are supported. Never use --trusted-python for autonomous agent-generated code.

## Validation and quarantine

The validator checks explicit models/identity/digest binding, exact inventory, file
hashes, canonical metadata, seeded reproduction, visibility separation, case design,
reference correctness, repeatability, incorrect-solution controls, and resource
contract. It reconstructs trusted generator material before executing reference or
starter code, so altered private artifacts do not become instructions to execute.
A receipt is written with check outcomes. Canonical reconstruction only applies to
known deterministic generators; it is not general natural-language ambiguity or
malicious input detection.

`suite` creates a staging area, validates each generated task, and moves accepted
bundles into accepted/ or rejected/duplicate bundles into quarantine/. Only accepted
unique task IDs and content signatures appear in the manifest. Each receipt remains
in validation-receipts/. A suite can finish with a partial accepted manifest and
all_expected=false; that is not an approved full dataset release. Duplicate rejection
is exact content fingerprinting across this batch; lexical overlap is reported as a
diagnostic, not semantic decontamination. Family templates intentionally repeat.

Configure seeds and selected family distribution:
```bash
python -m synthforge suite --count-per-family 8 --seed-start 0 --output runs/catalog
python -m synthforge suite --family analytics.ranked_orders --family data.incremental_upsert \
  --count-per-family 3 --seed-start 20 --output runs/selected
```
CLI bounds count-per-family 1–100 and total instances <=1000; the demonstrated dataset
has 128, not a 1000- or 10000-task scaling claim.

## Examples

Generate/validate one family:
```bash
python -m synthforge generate --seed 42 --family analytics.customer_segments --output runs/segmentation
python -m synthforge validate runs/segmentation --report runs/segmentation-receipt.json
```
Write candidate SQL to a separate file, then:
```bash
python -m synthforge score runs/segmentation --sql-file candidate.sql
```

Reference scoring examples from shipped researcher bundles:
```bash
python -m synthforge score examples/catalog/software_inventory --python-file examples/catalog/software_inventory/private/reference.py --trusted-python
python -m synthforge score examples/catalog/data_report --json-file examples/catalog/data_report/private/expected_output.json
```
