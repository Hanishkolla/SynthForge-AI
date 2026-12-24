# SynthForge AI benchmark card · v0.35.0

## Intended purpose

Local, reproducible research on generating, validating, mutating and evaluating synthetic professional tasks. Not a competitive LLM leaderboard, a human realism benchmark or a production sandbox. Use for controlled experiments or portfolio demonstrations.

## Data and membership

380 validated catalog IDs across 32 catalog families (31 roots + one composed), 24 original SQL pilot tasks. 326 distinct public and 310 distinct logical fingerprints. The final cumulative collection includes related variants, private oracle material and duplicate logical content; it is not split-safe by itself. The example split registry has 16 train, 6 validation and 10 evaluation tasks with family/ancestry continuity and structural checks. Separate prepared evaluation JSONL has no assistant labels. Synthetic source only; project MIT license. No external customer documents or protected datasets.

## Evaluation

Scored outcomes use executable SQL, JSON or trusted Python checks. Full pass on all attempted tasks is the main control metric. Missing/abstaining outputs count in denominator. Report family, submission kind, coverage and seed; show paired comparisons only on aligned tasks. The evaluated policies are small hand-authored deterministic controls, never LLMs. The paired benchmark produced 252 policy records (84 tasks times three policies). The generalization study produced 108 records across new-seed, unseen-family and budget-shift groups. The CPU curriculum study measures output-format routing from instructions/context, not solved tasks.

## Controls and uncertainty

The split audit was structural and lexical; no embedding model or external pretraining search. The adversarial evaluation rejected all 248 authored wrong candidates. In the ablation study, none of four public-example memorization attempts passed the full hidden tests. The small datasets are correlated by family/template. Do not compute naïve confidence intervals by treating all seed variants as independent. Family bootstrap in paired comparisons is descriptive; held-out constraint result is at a performance floor. Curriculum results report range over five repeated seeds, not independent-sample probability.

## Reproducibility and limitations

Use docs/setup-and-reproduction.md, docs/agent-evaluation-and-benchmarking.md, docs/dataset-quality-and-training.md and reports/research-release-*; data archive contains exact task contracts, run reports and manifests. Validate runtime versions, do not expose private evaluator artifacts to agents, and log API cost only from actual provider-reported usage. No live provider, actual LoRA, Docker execution or expert realism evidence. Full source is available for audit.
