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
