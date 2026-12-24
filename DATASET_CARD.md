# Dataset card — synthetic analytics pilot v0.2

**Developer:** SynthForge AI contributors
**Language:** English instructions; SQLite SQL; UTF-8 CSV
**Generation method:** Seeded procedural generation with fixed edge-case fixtures.
**Data source:** Entirely synthetic. No external data or real personal information.
**Task family:** analytics.monthly_paid_revenue
**License:** MIT for code and generated example artifacts in this repository.

## Data and task contract

The generator materializes 12 synthetic customer records and nine fixture orders plus a
configurable number of random orders (default 24). Each order has an artificial order ID,
customer ID, ISO date, paid/pending/cancelled status, and positive integer amount in cents.
The goal is to aggregate paid amounts grouped by region for an exact calendar month.

The v0.2 public bundle contains task ID, schema version, instructions, expected output
contract, artifact references and integrity hashes, tools, uncalibrated difficulty and
resource budget. The researcher-only private evaluator contains seed and generator
parameters, reference query, expected ordered rows, lineage, dataset membership,
rubric and provenance. This release ships a legacy example and a current example.
The 24 pilot instances can be reproduced from seeds 0–23 and the month cycle in the
raw v2 report. Every v2 pilot instance was accepted by the twelve-check validator;
the 24-entry manifest and private validation receipts are in reports/.

## Split and intended use

All executed pilot tasks have split **pilot**, not train/validation/evaluation. A v2 manifest validates within-manifest family disjointness; no held-out dataset was generated. Use for developing
and verifying local generation/evaluation infrastructure. Do not use this openly specified
family as a held-out benchmark. For future training experiments, partition on task family
and lineage, safeguard private evaluator artifacts, and version datasets.

## Limitations

One family and one workflow, no external expert validation, no empirical difficulty
calibration, no semantic diversity study, no distribution representativeness. The generator
and seeds are known publicly; answer regeneration and family memorization are possible.
This is neither a model-training release nor a hidden assessment.

## v0.7.0 catalog snapshot

Separate catalog dataset version 0.7.0, dataset ID synthforge.catalog.pilot.
All 128 accepted tasks were generated entirely from deterministic procedural
templates, with seeds 0–7 for each of 16 new task families. Distribution: 48
SQL data analytics, 40 software engineering, 40 data engineering. All are
pilot split; no training/validation/evaluation split experiment was run.
The original monthly revenue family is supported separately and revalidated
on its 24-configuration pilot; it is not mixed into the catalog manifest.

Each bundle contains public inputs and instructions, a private evaluator with
reference/expected outputs, and a matching validation receipt outside the bundle.
The downloadable snapshot includes all accepted artifacts, the manifest and raw
experiment report. Only public/ is an eventual agent-facing view; the complete
snapshot is researcher-only. Data is synthetic with no private external data,
licensed on the same MIT terms as the repository. No real personal information.
Executable references and hidden tests are private research artifacts, not secret
from a person given the full snapshot.

Observed: 128 unique exact content signatures, 16 normalized instruction
templates, 448 identical-instruction pairs within intentionally repeated
families, zero cross-family pairs with token Jaccard >=0.85. The lexical overlap
proxy and byte fingerprints are not semantic diversity or human realism measures.

Tasks are small professional analogues, not production-grade repositories or
warehouse workloads. Do not claim model learning or generalization based on
this convenience sample. See docs/CATALOG.md and EXPERIMENT_RESULTS.md.

## M19 dataset and experiment snapshot

Five new DevOps families use eight synthetic seeds (40 independently validated
root bundles). They represent offline records: dependency graphs, canary
telemetry, deployment objects, circuit breaker request replay and resource
pressure samples. No real infrastructure, production incidents or personal data.

The M19 versioned registry contains 84 selected root bundles (four seeds per
21 catalog families), all split pilot, 24 analytics / 20 software / 20 ETL /
20 DevOps. Full registry verification is recorded in the summary. The registry
snapshot contains private oracle/reference data; only a fresh public view may be
passed to an evaluated agent. Original 24 legacy pilot bundles and 63 derivatives
are not added to this benchmark snapshot. All are convenience samples, not
held-out model generalization data. MIT licensing retained. No actual LLM or
expert review results included.

## M26 expanded synthetic domains and training partition

40 document and 40 AI root bundles (five families each, eight seeds). Text,
CSV-like tables, structured JSON, synthetic service/retrieval records and
Python validation cases only; no external corpora or personal information.
Final 80 admitted; one pre-release duplicate was quarantined in the initial
batch and generator public-example variation improved. Separately retain
14 admitted advanced mutations, six two-parent reports, and seven verified
train-only feedback children (four adds and three replacements).

The split registry includes 32 selected roots: train 16 (8 families),
validation 6 (3 families), evaluation 10 (5 families), audited over 316
cross-split pairs. No structural blockers or lexical review flags were
found in that particular partition. Prepared train/validation JSONL includes
assistant targets from private canonical references. Evaluation JSONL has only
public messages, while evaluator data remains in the researcher-only registry.
The improvement registry is separate train-only; held-out data is not used in
improvement selection. No model training on this dataset has taken place.
MIT terms remain applicable to generated artifacts and code.

## v0.35.0 cumulative researcher archive

380 catalog task IDs and 24 original legacy SQL bundles were revalidated (404
total IDs); 326 distinct public and 310 logical signatures in the catalog.
Includes original roots plus mutated, composed, improved and stress/control
variants, with source labels and parent IDs in the manifest. These related
samples are not independent workflows. This complete archive has private
answers and must remain researcher-only for any held-out evaluation. For
split-safe supervised use, use the separate audited 16/6/10 snapshot and
prepared training records; evaluation JSONL has no solution targets. Sample
public export files include JSON, JSONL, CSV, Parquet, Hugging Face-style
JSONL, instruction prompt JSONL and sanitized trajectory events. License: MIT.
No real patient, financial, user or company records are included.
