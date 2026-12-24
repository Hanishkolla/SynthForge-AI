# Mutation, dataset registry and agent runtime

Use Python 3.11+ (verified on Linux Python 3.12). Earlier original monthly SQL
pilot remains working; new mutation/registry/evaluation commands cover the sixteen
catalog families, not the legacy pilot. Earlier root dataset version/IDs are preserved.

## Local reproducibility

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m synthforge suite --count-per-family 1 --output runs/catalog
python scripts/mutation_registry_experiment.py runs/catalog/accepted runs/experiment12
python -m synthforge baseline runs/catalog/accepted --per-family 1
```

The experiment derives 63 children (all applicable operators per family) with fixed
seeds, replays canonical validation, publishes and verifies two four-object
snapshots, checks rollback, and runs a deterministic public-only baseline. Actual
release experiment used the first seed of each family in the v0.7 validated dataset.

## Mutation and version registry

```bash
python -m synthforge generate --family analytics.duplicate_events --seed 1 --output runs/root
python -m synthforge mutate runs/root --operator reseed --seed 47 --output runs/child
python -m synthforge validate runs/child
python -m synthforge registry runs/registry publish 1.0 runs/root
python -m synthforge registry runs/registry publish 1.1 runs/child
python -m synthforge registry runs/registry verify 1.1
python -m synthforge registry runs/registry diff 1.0 1.1
python -m synthforge registry runs/registry rollback 1.0
```

Operators: reseed (first mutation only), shuffle_rows (SQL), expand_cases (Python
repair), context_variant, tighten_budget. Mutation recipes are private. Exact
public content dedup excludes context/ID/seed; logical SQL dedup also ignores table
row ordering. An expanded private evaluator with identical public task is not
allowed alongside its parent in the same snapshot. Family splits remain stable
across versions. Use optional JSON --split-map mapping family to split. This is
single-writer local storage, not semantic novelty or signed tamper protection.

## Docker: opt-in, not live verified here

```bash
docker build -t synthforge-worker:0.12 docker
python -m synthforge docker-check
python -m synthforge docker-plan
python -m unittest discover -s tests -p test_mutation_registry_and_runtime.py -v
python -m synthforge score runs/python-task --python-file candidate.py --docker-python
```

Build and verify the trusted local image and local Docker context before use.
Image base tag isn't pinned by digest; do not treat it as a reproducible security
release. No Docker CLI present in this environment. The live test automatically
skips unless the daemon and trusted image are accessible. The runner has no host
mounts, network, extra capabilities or secrets, with a strict output protocol,
configured CPU/memory/PID limits and cleanup checking. Simulated timeout,
malformed output, oversize output and cleanup failure tests do not prove isolation.
Don't run arbitrary agent Python with --trusted-python; provider code cannot use
that path. Baseline only evaluates the unchanged registered public starter as
trusted, intentionally a negative control.

## Optional provider requests

Explicitly set provider API credentials in the environment (never commit keys).
Network calls can incur real costs and send public synthetic artifacts to the
configured API. One provider request per evaluation; no tools or retries.
No live calls were made for this release.

```bash
python -m synthforge provider-evaluate runs/root --provider openai --model YOUR_MODEL --allow-network
python -m synthforge provider-evaluate runs/root --provider anthropic --model YOUR_MODEL --allow-network
```

OpenAI-compatible endpoints may use --base-url and --token-field max_tokens.
An HTTP endpoint must be loopback; remote endpoints require HTTPS. For Anthropic
the key is ANTHROPIC_API_KEY, for OpenAI OPENAI_API_KEY; override using --key-env.
No automatic provider switching. The model must respond with one structured JSON
proposal containing a kind and candidate string. SQL and JSON are evaluated
offline; model Python is blocked if Docker is unavailable. Token usage is recorded
only if supplied by the provider. No estimated cost or fabricated usage. Request
formats are based on the official API references:
- https://developers.openai.com/api/reference/resources/chat
- https://platform.claude.com/docs/en/api/messages

## Evidence and interpretation

See reports/mutation-registry-experiment.json for each actual mutation, reference checks,
version diff, baseline traces and Docker preflight. Results are procedural
convenience samples, not a benchmark of general model performance. Baseline
abstentions are not silently discarded: the full-pass rate over all attempted
tasks is separately reported. Mock response fixtures demonstrate adapter contracts
and private data exclusion; they are not model evaluations.
