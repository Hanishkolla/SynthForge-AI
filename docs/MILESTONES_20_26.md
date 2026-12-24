# Milestones 20–26 — research release guide

## Run locally

Python 3.11+ (Linux 3.12 verified). Install the project and run the full suite.

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m synthforge catalog
python -m synthforge suite --count-per-family 2 --output runs/all_catalog
```

The exact release experiment is reproduced with
`python scripts/release26_experiment.py ORIGINAL_ACCEPTED DEVOPS_ACCEPTED OUTPUT`
using the v0.7 accepted catalog and v0.19 accepted DevOps datasets. Source reports
contain actual raw results. The research archive contains the 80 new roots,
advanced mutations, composition registry, clean split registry, improvement
registry, prepared SFT JSONL, and low-rank smoke checkpoint. Complete bundles
contain private reference/evaluation data; researcher access only.

## M20–21: document and AI engineering families

Five document families: invoice extraction, mixed table normalization, purchase
order/receipt reconciliation, document classification, approved policy revision
resolution. Public input includes synthetic text records and separate, byte-bound
document artifacts (not OCR or PDF parsing). Five AI engineering families:
retrieval ranking, context budget, tool routing, structured citation audit,
structured-response Python repair. These are independent offline oracle tasks,
not live RAG services or model inference. Each seed materializes a public task
and private harness/answer bound by the canonical validation checks.

```bash
python -m synthforge generate --family document.invoice_extract --seed 1 --output runs/invoice
python -m synthforge generate --family ai.retrieval_ranking --seed 2 --output runs/retrieval
python -m synthforge validate runs/invoice
```

## M22: advanced mutations and composition

Three new input operators (in addition to five previous operators):
`permute_inputs` for declared order-invariant collections,
`inject_distractor` for explicit distractor-invariant report families,
`alternate_invoice_layout` for syntactic newline/semicolon variants.
The expected answer remains the original independent oracle, so canonical
validation checks the reference against the unchanged ground truth. No-op,
unsupported or invalid mutations are rejected before publication.

```bash
python -m synthforge mutate runs/invoice --operator alternate_invoice_layout --seed 3 --output runs/invoice_alt
python -m synthforge compose runs/invoice runs/retrieval --output runs/composed
python -m synthforge validate runs/composed
```

Composition is a separately supported derived family, `composition.report_pair`.
It accepts two distinct JSON-report families, two validated parents, and exact
left/right output. Parent generation records and IDs are private, replayable,
and bound to the child identity. Nested compositions and mutations of a
composition are not supported. The registry requires parents to be published
with or before the child, and split continuity between parents and child.

## M23–24: contamination and adversarial candidates

Publish family-disjoint splits via a split-map JSON file (each key is a
family and value is train, validation or evaluation). Split membership is a
registry property; canonical root bundle metadata remains pilot.

```bash
python -m synthforge registry runs/my_registry publish 1.0 runs/train_bundle runs/eval_bundle --split-map splits.json
python -m synthforge contamination runs/my_registry 1.0 --output runs/audit.json
python -m synthforge reward-test runs/all_catalog/accepted --per-family 1 --output runs/reward.json
```

The contamination audit evaluates every cross-split pair for same task,
overlapping families including composition ancestors, shared transitive
ancestry, exact/logical signatures and whole input-artifact match. Lexical
TF-IDF and optional user-supplied semantic vectors are review flags, not
semantic proof or automatic blockers. External vectors follow M14 format.
Clean audit means the implemented blockers were absent, not that no
contamination could exist. All 316 cross-split pairs passed in the clean
release registry; four deliberate injected pairs were blocked.

Reward tests run known authored wrong SQL, JSON and trusted Python controls
against validated canonical tasks; no arbitrary attacker Python is executed
on the host. Check malformed/duplicate JSON, wrong values/types, excess keys,
input echo, candidate byte limits, writes/multiple SQL statements, buggy
starter, public-example memorization and empty output. Partial-credit on
incomplete submissions is recorded distinctly from a full false acceptance.
Exact oracle replay is a known legitimate positive control and demonstrates
that an exact-output scorer cannot establish reasoning or provenance.
Author-supplied controls are not a comprehensive attack suite.

## M25: train-only improvement

Only exclusively train-split snapshots are eligible. The loop checks split
membership before evaluator execution, records deterministic baseline failure
categories, proposes a bounded set of family-specific mutations, verifies
each candidate, rejects duplicates, and publishes a new version only when it
adds unique input signatures or replaces its own parent with strictly more
hidden cases. It records before/after outcomes without selecting on held-out
data. The final evaluation snapshot is separate and unchanged.

```bash
python -m synthforge improve runs/train_registry 1.0 1.1 --output runs/improvement --max-candidates 12
python -m synthforge registry runs/train_registry rollback 1.0
```

The release's eight-task training snapshot grew to 12, adding four new unique
inputs and replacing three tasks with six additional private cases. The
baseline solved 1/8 before and 1/12 after, so **no improvement in agent success
rate is claimed**. The measured improvement is dataset coverage and evaluator
case coverage.

## M26: prepare, smoke, optional train and held-out evaluation

```bash
python -m synthforge prepare-training runs/split_registry 0.26.0 --output runs/prepared
python -m synthforge lora-smoke --steps 120 --output runs/lora_smoke.json
python -m synthforge training-check --model-dir path/to/local/model
```

`prepare-training` consumes a verified registry with all three nonempty
train/validation/evaluation splits. Reaudits actual tasks for contamination.
Requires explicit `--allow-review-flags` only after reviewing similarity
warnings. Writes checksummed `train.jsonl` and `validation.jsonl` (system,
public user prompt, assistant target) and `evaluation_public.jsonl` with
no assistant solution. The release has 16 train / 6 validation / 10 evaluation
records across distinct families. No evaluation targets are included in the
prepared files. The private registry still contains researcher-only evaluators.

**Actual CPU optimization:** the smoke fits low-rank factors A/B to a synthetic
linear regression while the base weight matrix is frozen and hash-checked.
120 updates, 64 training / 16 validation observations. Train MSE 0.279176 →
0.013540; validation MSE 0.281835 → 0.017655. This is real numerical training,
but it is not an LLM, not PEFT integration verification, not task success and
not evidence of task-family generalization.

### Optional real language-model LoRA

A trusted local model directory with safetensors weights and compatible
tokenizer is required. User installs optional dependencies explicitly:

```bash
python -m pip install -e ".[training]"
python -m synthforge training-check --model-dir path/to/local/model
python -m synthforge train-lora runs/prepared path/to/local/model --output runs/local_adapter --steps 50 --rank 4 --target-module q_proj --target-module v_proj --device cpu
python -m synthforge evaluate-lora runs/prepared runs/split_registry 0.26.0 path/to/local/model runs/local_adapter --output runs/held_out_results.json
```

No automatic model downloads, no remote custom model code, no pickle model
weights; models/tokenizers must be locally and lawfully supplied. Select
architecture-appropriate target modules and context limit. The optional
training implementation uses prompt-masked causal loss, fixed seeded
example order, frozen base + LoRA factors, validation loss, adapter/tokenizer
checkpoint, source weights/tokenizer identity, and actual training telemetry.
It excludes held-out tasks from the optimizer. Separate optional held-out
evaluation binds the checkpoint to the prepared manifest and base model
identity, then evaluates base and adapted models against researcher-held
oracles using public-only workspace copies. Model-generated Python is graded
only through Docker (no host fallback). If the context is too long, examples
are rejected rather than silently truncated; the model may need a larger
context window and compute budget.

Official APIs consulted for the optional integration:
- https://huggingface.co/docs/peft/main/en/tutorial/peft_model_config
- https://huggingface.co/docs/transformers/en/model_doc/auto

PyTorch, Transformers, PEFT, and local model weights were absent in the
verification workspace. Thus real LLM training, adapter load/inference,
and executable before/after LLM evaluation remain **not run**. Tests cover
the local gate, prepared data integrity, split isolation, and numerical
factor-only smoke. No claims of LLM training improvement or generalization.
