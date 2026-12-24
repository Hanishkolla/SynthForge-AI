# Agent evaluation and benchmarking

## Reproduce offline

Python 3.11+; verified Linux Python 3.12. From the extracted project directory:

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m synthforge suite --count-per-family 4 --output runs/catalog19
python -m synthforge metrics runs/catalog19/accepted --per-family 4 --output runs/metrics19.json
python -m synthforge benchmark runs/catalog19/accepted --per-family 4 --store runs/experiments.sqlite --output runs/benchmark19.json
python -m synthforge experiments runs/experiments.sqlite list
python -m synthforge calibrate runs/benchmark19.json --agent deterministic_sql_preview_v1
python -m synthforge failures runs/benchmark19.json --output runs/failures19.json
```

To reproduce the precise release experiment using the previous accepted
v0.7 and mutation v0.12 datasets, run the included
`scripts/agent_benchmark_experiment.py ORIGINAL_ACCEPTED MUTATION_ACCEPTED OUTPUT`.
The script generates/validates 40 DevOps instances, selects four seeds per
family, publishes and verifies an 84-task local registry snapshot, measures
quality, and tracks three policies on all 84 tasks. The results package
contains the actual snapshot, experiment SQLite database, raw report,
DevOps tasks/receipts, and matched mutation metrics.

## Action trajectories

```bash
python -m synthforge generate --family analytics.ranked_orders --seed 42 --output runs/rank
python -m synthforge trajectory runs/rank --policy sql --max-steps 8
python -m synthforge generate --family devops.dependency_impact --seed 42 --output runs/incident
python -m synthforge trajectory runs/incident --policy devops
```

Actions: declared text read, read-only SQL preview, virtual Python draft edit,
Docker-only public example test, submit, abstain. Failed actions are logged
with generic failure codes; raw query/draft text is not retained in traces.
Limits: action steps, reads and bytes, preview calls bounded by task's execution
budget, draft edits, cooperative wall deadline. Grading is separate from preview.
Provider Python must use Docker; no fallback. In-process policy adapters are
trusted code, not sandboxed. Recorded validation, agent and score timings are
local wall timings, not hard enforcement or resource utilization.

## Quality and realism metrics

Diversity: domain/family entropy in bits, observed category normalization,
declared skill/tool coverage, structural signature frequencies, exact and
logical duplicate excess count, lexical TF-IDF cosine distance and threshold
near-pair count. Pair cap uses fixed-seed uniform sampling if needed. The matched
mutation diagnostic uses one shared TF-IDF space; separate corpus distances
are not directly comparable because their IDF weights differ. Public identity
fingerprints intentionally ignore context/budget; expanded private tests can
share public identity. Semantic embeddings are unmeasured by default; optional
`--embeddings` accepts JSON `{"model":"external embedding model","vectors":{"task_id":[...]}}`
covering every selected ID with finite, same-dimension, nonzero vectors.
Supplied vectors aren't verified as model-generated. Realism structural checks
count public context, artifact, output, constraint and canonical validation
presence; they do not establish professional realism. Optional `--reviews`
accepts a JSON list of task_id, reviewer, and ratings (workflow, artifacts,
constraints, domain_correctness integers 1–5). User-supplied labels are not
verified credentials. No expert reviews were performed in the release.

## Difficulty calibration and failure analysis

Calibration uses observed full-pass status for one agent. Abstentions count
as noncompletion, infrastructure/transport unavailable outcomes are excluded.
Pool-adjacent-violators fits nonincreasing pass fractions for observed
difficulty bins; missing bins remain null. Leave-family-out Brier compares
calibrated pass predictions to training-fold constant rate. Wilson intervals
are naïve binomial summaries (siblings violate independence). Original
difficulty labels remain heuristic, calibration is exploratory. No training,
learner improvement or generalization result inferred.

Failure category derives from observable status/score reason. For example,
SQL rejected vs incorrect output, executable case failure, infrastructure
block, timeout, invalid action, incomplete execution. Optional external
`--reviews` accepts task_id, agent, reviewer, category, rationale. Human
review annotation does not overwrite original deterministic observation.

## Experiment tracking and provider adapters

SQLite config contains seed, actor configurations, environment versions,
task IDs and public/private hashes, optional verified registry source.
Outcomes are unique by experiment / agent / task and bound to that config.
Completed status requires all expected rows. Interrupted jobs remain failed
with available outcomes; no auto-resume. Store is local and not signed.

The default benchmark compares three hand-authored deterministic control
policies. It is not a cross-LLM benchmark. A user may supply a strict JSON
configuration (`--config`) using `kind: "provider"` for one-shot or
`kind: "provider_actions"` for multi-step. Example configuration
(`docs/provider_benchmark.example.json`):
select real model identifiers and set the corresponding API key environment
variables. Invoke with explicit `--allow-network`. This may incur real costs
and sends only synthetic public artifacts/observations to the configured API.
Model Python is blocked without Docker. Mock fixture tests cover OpenAI and
Anthropic request shapes, multi-step usage accounting and paired provider
tracking; no real model calls took place. Provider output caps reserve maximum
requested output per call (including unknown usage); input bytes are bounded.
Model usage/cost remains null when unreported; optional positive rate inputs
and pricing_source estimate USD for complete observed usage only.

```bash
python -m synthforge benchmark runs/catalog19/accepted --config docs/provider_benchmark.example.json --per-family 1 --allow-network --store runs/provider.sqlite --output runs/provider.json
python -m synthforge provider-evaluate runs/rank --provider openai --model YOUR_MODEL --multi-step --max-steps 5 --max-total-output-tokens 4096 --allow-network
```

The benchmark also accepts `--registry-version VERSION` with a registry
root instead of the accepted directory. It verifies the snapshot and allows
pilot/evaluation split entries only. Report full-pass over all attempts plus
conditional scores, paired eligible comparisons and family cluster resampling.
A control with 100% among a few scored tasks is not a 100% overall-success model.

## Offline DevOps scenarios

All five families are bounded offline incident JSON fixtures. The independent
oracles and executable reference implementations model workflow correctness,
not the behavior of a real Kubernetes cluster or network. No failure injection
on production services. Validate and score the JSON output locally:

```bash
python -m synthforge generate --family devops.circuit_breaker --seed 42 --output runs/circuit
python -m synthforge validate runs/circuit
python -m synthforge score runs/circuit --json-file candidate.json
```

The release includes 40 accepted DevOps roots; all 80 incorrect controls rejected.
The earlier 128 catalog roots, 63 derivatives and 24 legacy pilot task results
remain preserved. See reports/agent-benchmark-summary.json for actual data, metrics,
baseline results, and limitations.
