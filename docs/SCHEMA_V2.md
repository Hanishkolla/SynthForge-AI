# Schema v0.2: lifecycle contract and compatibility

## Goals

A professional synthetic-task platform needs machine-readable, versioned messages
across generation, validation, agent execution and research tracking. The public task
defines what the agent may see and do. The private evaluator contains information
needed for reproducibility and scoring, but not exposed to agents. Validation results
are separate receipts so the task cannot claim its own acceptance.

## Five exported documents

| Document | Visibility | Contents |
|---|---|---|
| PublicTaskV2 | Agent-facing (future isolated copy) | Task identity, domain/subdomain/family, title, context, instructions, artifact hashes, initial state references, tools, constraints, public test refs, expected output contract, heuristic difficulty, resource budget |
| PrivateEvaluatorV2 | Researcher only | Bound public digest, generator version/seed/parameters/method, provenance, lineage/mutations, dataset version and split, hidden test refs, typed oracle, rubric, external API cost estimate, quality metadata, migration origin, validation policy |
| ValidationReceipt | Researcher only | Validator version, task ID when parseable, canonical contract digests, acceptance status and named check results |
| PilotConfiguration | Researcher only | Schema version, seed/month/size, dataset version, resource budget |
| DatasetManifest | Researcher only | Dataset/version, task IDs, family grouping and split assignments |

JSON Schemas are exported in `schemas/v0.2/`. Pydantic rejects unknown fields and
wrong primitive types, and v2 version/kind fields are explicitly required. Some
cross-field rules are Python model validators rather than expressible JSON Schema
keywords; schema-only validation in another language is not equivalent to this
runtime's complete validation.

## Invariants

- Relative artifact paths must be normalized, portable and free from traversal,
  Windows device names, and reserved public/private metadata paths. Unique paths
  are checked case-insensitively within each visibility boundary.
- Initial environment and public test references must point at public artifacts
  with the correct roles; only private reference/hidden-test/evaluator roles belong
  in private manifests.
- A SQL output contract lists unique typed columns and expected ordering. Oracle row
  width, column names and scalar types must match; the SQL pilot then checks the
  actual results independently.
- Rubric criterion IDs are unique and points are positive; passing points cannot
  exceed available points. All-or-nothing requires all points.
- Parent lineage IDs are unique, every parent has a mutation record, no task can
  parent itself, and mutation/composition requires parent lineage. The global graph,
  mutation operator execution and transitive cycle detection are future work.
- Heuristic difficulty has no empirical evidence; measured quality values require
  a unit and evidence reference. The pilot only permits unmeasured quality metadata,
  and actual correctness observations appear in validation receipts.
- The pilot manifest rejects duplicate task IDs and a family group crossing train,
  validation or evaluation splits. Pilot entries cannot mix with benchmark splits.
  It checks the supplied manifest, not contamination across separate manifests,
  semantic duplicates, or arbitrary claimed family labels.

## Identity and version semantics

- `0.1`: original task schemas, generator version `1`, task IDs `sf-...`.
  Legacy source and JSON Schemas remain unchanged.
- `0.2`: new strict contract version, v2 generator record `1.0`, task IDs
  `sf2-...`. The generation algorithm is unchanged; only metadata schema and
  identity encoding changed. The generator version must be bumped when data
  generation semantics change.
- v2 ID = prefix plus first 24 hexadecimal SHA-256 characters of canonical JSON
  containing schema version, domain, family, generator record including seed and
  parameters, lineage, and resource budget. Canonical JSON is UTF-8, sorted keys,
  compact separators, no NaN/Infinity.
- Dataset membership/version is separate from task identity; same task may be
  registered in a new dataset version with the same ID. No registry stores
  historical dataset membership yet.
- The private evaluator contains the full SHA-256 of the canonical public model.
  A change to instructions, artifacts or budget invalidates that binding; the
  pilot also reconstructs supported metadata, so rehashing altered instructions
  is insufficient to pass executable validation.
- Artifact SHA-256 values cover actual bytes independently of contract digests.
  The receipt binds canonical public/private models and current checked files
  through the manifest. It is a local observation, not a signed certificate or
  durable assertion if contents change. Rerun validation before scoring.

IDs are not authentication tokens. Hashes are not signatures; a public task ID can
potentially be searched or regenerated from known low-entropy configurations.

## Explicit migration

```bash
python -m synthforge migrate examples/pilot_task --output runs/migrated-v2
python -m synthforge validate runs/migrated-v2 --report runs/migrated-v2-receipt.json
```

A migration must have an explicit v0.1 public/private version, accepted legacy
validation, and fresh output path outside the source. It copies public CSV/SQLite
bytes without regeneration, reconstructs v2 metadata using default pilot budget
and dataset version 0.2.0, preserves the original reference/oracle, records legacy
ID and canonical source model digests, and validates the staged v2 bundle before
publishing. It does not mutate history or silently rewrite the source.
The migrated v2 ID/public document equals direct v2 generation for the matching
default configuration and artifacts. Private documents differ by migration provenance.

Migration is one-way v0.1 → v0.2. Unknown, missing or mismatched versions are rejected
at the CLI boundary. Source digests are recorded at conversion; independently
proving source provenance later requires the retained original source. No generalized
migration graph is implemented.

## Budget semantics

For the SQL pilot, time is the **nominal** SQLite progress-handler deadline (100–1000 ms),
candidate SQL bytes are 512–16384, and result rows 4–100. The runner executes one
candidate query per scoring call. It validates reference SQL under the same budget.
A generic contract can declare memory or token limits, but the pilot rejects those
because it cannot enforce them. No hard CPU/OS resource, memory, network or agent token
sandbox is implied.

## Scope and future extension

The generic shapes encode all six planned domains, SQL and private artifact-based
oracles, mutation pedigree, partial-credit rubrics, and quality observations.
Only the established SQL pilot's specific contract is executable today. Generic
artifact execution, mutation generation, partial-credit scoring, actual measured
realism/learnability, and train/evaluation publication are future milestones.
