# Final release v0.35.0: install, reproduce and demonstrate

## Scope and files

All 35 milestone implementation deliverables are present, at the verified local research-prototype scope. External execution/publishing/realism checks remain open. See the benchmark card and paper. The separate researcher archive contains `catalog/` (380 distinct task IDs), `legacy/` (24 legacy task bundles), `manifest.json`, `reports/`, sample public exports, a split-safe prepared dataset and original split registry. It is NOT a single contamination-clean train/test split. Keep the archive private; never put private evaluator artifacts or held-out answers in an agent workspace or public GitHub repository if you intend to preserve a benchmark.

## Windows PowerShell

Extract the source archive and the separate research archive into sibling directories. Open PowerShell in the extracted SynthForge-AI directory. Python 3.11 or 3.12 is required. Windows has not been executed in this environment.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[web,parquet]"
python -m unittest discover -s tests -v
$env:SYNTHFORGE_API_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:SYNTHFORGE_API_TOKEN
python -m synthforge serve --workspace runs/dashboard --source ../SynthForge_Research_v0.35/catalog --reports ../SynthForge_Research_v0.35/reports --prepared ../SynthForge_Research_v0.35/prepared_training
```

Open http://127.0.0.1:8765, paste the printed local token and click Connect. Swagger UI: http://127.0.0.1:8765/docs. Use Authorize with the same token. The process binds only to loopback. Without the dataset, omit the source/reports/prepared arguments and generate tasks in an empty workspace.

## Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[web,parquet]'
python -m unittest discover -s tests -v
export SYNTHFORGE_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
printf '%s\n' "$SYNTHFORGE_API_TOKEN"
python -m synthforge serve --workspace runs/dashboard --source ../SynthForge_Research_v0.35/catalog --reports ../SynthForge_Research_v0.35/reports --prepared ../SynthForge_Research_v0.35/prepared_training
```

Use the same browser instructions. Keep token private and do not commit it. For a plain CLI install use `pip install -e .`; web and Parquet extras are optional, but necessary to reproduce those tests and outputs.

## Docker (optional, externally unverified)

Use a Docker-capable host and follow the worker guide in docs/MILESTONES_8_12.md. Build the documented worker image:

```bash
docker build -t synthforge-worker:0.12 docker
python -m synthforge docker-check --image synthforge-worker:0.12
python -m unittest discover -s tests -v
```

If the CLI or image is missing, isolation-dependent grading must remain blocked. Never substitute trusted host execution for untrusted submissions.

## Reproduce final studies

From the extracted source repo, with the research archive sibling:

```bash
python -m synthforge curriculum ../SynthForge_Research_v0.35/prepared_training --output runs/curriculum-replay.json
python -m synthforge generalization ../SynthForge_Research_v0.35/split_registry 0.26.0 --output runs/generalization-replay
```

The ablation CLI needs a direct directory of catalog bundles (not registry objects). For the exact 16-family release ablation, select the first verified path per family from train, validation, then evaluation in the snapshot, using the following script:

```python
from pathlib import Path
from synthforge.contamination import registry_splits
from synthforge.catalog_validation import load_catalog
from synthforge.ablation import ablation_experiment
import json
root=Path("../SynthForge_Research_v0.35/split_registry")
g=registry_splits(root,"0.26.0")
picks={}
for p in g["train"]+g["validation"]+g["evaluation"]:
    picks.setdefault(load_catalog(p)[0].family,p)
out=Path("runs/ablation-exact")
report=ablation_experiment(list(picks.values()),out)
(out/"report.json").write_text(json.dumps(report,indent=2))
```

Export and validate independently:

```bash
python -m synthforge export ../SynthForge_Research_v0.35/catalog --format parquet --output runs/public-parquet
python -m synthforge catalog
python -m synthforge suite --count-per-family 1 --output runs/new-catalog
```

The cumulative release assembler `scripts/release35_dataset.py` requires the historical run directory structure as specified in its source; the delivered cumulative archive removes the need to reproduce earlier runs before using the final dataset. Use manifest IDs/hashes for audit, and `materialize_record` to recreate a task from trusted private generation metadata. Exact byte equality is limited to matching runtime/SQLite versions.

## Optional actual LoRA

Install `pip install -e '.[training]'`, supply trusted local safetensors model weights, and check readiness. No network downloads are performed by training. Use the same model/seed/budget for each order.

```bash
python -m synthforge training-check --model-dir /path/to/local-model
python -m synthforge train-lora ../SynthForge_Research_v0.35/prepared_training /path/to/local-model --output runs/lora-random --steps 80 --schedule random
python -m synthforge train-lora ../SynthForge_Research_v0.35/prepared_training /path/to/local-model --output runs/lora-curriculum --steps 80 --schedule easy_to_hard
```

Run `evaluate-lora --help` for executable held-out evaluation. Choose token context and target modules that suit the local model. This optional path was not executed. The CPU routing and linear smoke studies are not LLM training. An unfiltered LLM comparison requires a separately designed, ethically safe and explicitly labeled dataset; do not publish corrupted bundles as trusted tasks.

## API surface

All `/api/*` requests require Bearer token. Public health and docs do not expose task data. API validation errors are structured, HTTP bodies are capped at 64 KiB, requests are rate limited, jobs are single-worker and persisted in SQLite. List routes are bounded and paginated where appropriate. Read and write paths accept IDs, not filesystem paths.

| Method | Route | Purpose |
|---|---|---|
| GET | /health, /api/readiness, /api/overview | Service and research data status |
| GET | /api/catalog, /api/tasks | Families and paginated filtered tasks |
| GET | /api/tasks/{id}, /api/tasks/{id}/artifact/{name} | Validated public contract and declared artifact |
| POST | /api/tasks/generate, /api/tasks/mutate, /api/tasks/validate | Background generation, mutation, gate |
| POST | /api/evaluate, /api/benchmarks | Local fixed policy evaluations |
| GET | /api/experiments, /api/experiments/{id} | Experiment metadata and sanitized results |
| GET | /api/experiments/{id}/trajectories | Public event JSONL |
| GET | /api/datasets | Local version history |
| POST | /api/datasets/publish, /api/datasets/{version}/rollback | Registry operations |
| POST | /api/training/curriculum | CPU routing study (prepared data required) |
| GET | /api/jobs, /api/jobs/{id} | Persistent background job status |
| POST | /api/jobs/{id}/retry | One retry of failed original |
| GET | /api/reports/{name} | Safe aggregate release reports |
| POST | /api/export | Public-only JSON, JSONL, CSV, Parquet, HF-style and instruction input |

Example PowerShell request:

```powershell
$headers = @{Authorization="Bearer $env:SYNTHFORGE_API_TOKEN"}
Invoke-RestMethod -Uri http://127.0.0.1:8765/api/overview -Headers $headers
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8765/api/tasks/generate -Headers $headers -ContentType application/json -Body '{"family":"document.invoice_extract","seed":42}'
```

## Demo sequence (3–5 minutes)

1. Start dashboard with researcher archive. Show actual dataset counts and domains; explain related variants.
2. Inspect a public invoice task and export only public data.
3. Generate a new seed, mutate it, view validation job and baseline evaluation.
4. Queue a small benchmark and inspect the result; explain why abstention is counted.
5. Show curriculum proxy results, generalization floor, ablations and version publishing.
6. Open the paper, raw reports and test log. Explain which external tests are unverified.

Browser smoke: install Playwright and its Chromium binary, start server, then run `python scripts/dashboard_smoke.py --output runs/browser-check`. The local execution host lacked the real browser binary, so this is pending. Node adapter smoke `node scripts/dashboard_client_smoke.cjs` exercised the actual JavaScript API flow but was not visual.

## GitHub release

The local repository has milestone commits. There is no configured Git remote, so actual publication is pending. Create a new empty repository under your own GitHub account and inspect files before publishing. Source ZIP is GitHub-ready, but `git archive` does not include the local commit history. To preserve existing commits use the local Git working tree or the provided Git bundle. Never upload private researcher data for a confidential evaluation.

```bash
git clone /path/to/extracted/SynthForge-AI/release/SynthForge_AI_v0.35.git.bundle SynthForge-AI
cd SynthForge-AI
git remote remove origin
git remote add origin https://github.com/YOUR-USERNAME/SynthForge-AI.git
git push -u origin main
git push origin v0.35.0
```

If extracting source instead, run `git init`, add/commit, rename branch main, set remote and push. Add a release named v0.35.0 and attach only intended public assets. GitHub Actions includes Linux/Windows verification and dependency audit; those remote workflows have not executed here.
