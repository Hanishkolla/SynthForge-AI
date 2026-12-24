# Research methodology

## Research questions and hypotheses

| ID | Research question | Hypothesis | Status |
|---|---|---|---|
| H1 | Can a deterministic professional task pipeline reproduce a solvable task and reject deliberate mistakes? | Seeded tasks reproduce and independent oracles match SQL references; predeclared negative controls fail scoring. | Evaluated on the single-family pilot |
| H2 | Do mutation operators expand coverage without reducing correctness? | Constraint-preserving mutations increase structural/semantic coverage with high validity. | Planned |
| H3 | Does predicted difficulty track agent performance? | Greater required operations correlate with lower success under fixed budgets. | Planned |
| H4 | Does automated filtering improve dataset utility? | Filtered synthetic data improves held-out family success over unfiltered data at equal compute/sample budget. | Planned |
| H5 | Does curriculum order affect sample efficiency? | A difficulty-ordered curriculum improves learning at matched training budgets. | Planned |
| H6 | Can evaluation avoid contamination and gaming? | Family-disjoint splits, lineage and perturbation tests reduce leakage and shortcut scores. | Planned |

H1 is only a correctness pilot. H2–H6 cannot be inferred from success of the reference SQL.

## Pilot experiment design

- **Question:** Can independently derived expected rows grade generated analytics tasks
  and reject known wrong queries?
- **Operational hypothesis:** All 24 predetermined task configurations validate; their
  reference SQL and an alternative valid CTE agree with the oracle, while each of five
  predeclared negative control queries fails.
- **Dataset:** Seeds 0–23, cycled through February 2024 (leap year), January 2025 and
  December 2025 (year boundary). Each task contains 12 synthetic customers and 33 orders
  (nine designed fixtures and 24 pseudorandom orders).
- **Independent variables:** Seed, month, candidate SQL strategy.
- **Dependent variables:** Task validation acceptance, reference correctness, match of
  observed positive/negative control outcomes, total elapsed pilot wall time.
- **Positive controls:** Reference join/aggregate; logically equivalent CTE.
- **Negative controls:** Omitted paid-status filter, omitted date filter, inappropriate
  DISTINCT aggregation, wrong sort direction, and destructive SQL.
- **Additional tests:** Schema and artifact tampering, corrupt databases, invalid SQL,
  private data separation, deterministic replay, row and SQL size bounds, and query
  progress-handler interruption.
- **Execution:** Each candidate evaluated against its task's same SQLite snapshot. No LLM
  judge, agent, model training or external data is involved.
- **Baseline:** The independently coded reference solution. It is a known-correct
  control, not an agent baseline.
- **Acceptance:** 24/24 valid and reference-correct; all 144 control results match
  expected pass/fail. See docs/experiment-results.md.

## Uncertainty and limitations

The instances are deterministic, convenience-selected, share the same task family, and
use deliberate controls. Counts are descriptive; they are not independent draws from
real professional tasks. No confidence interval or p-value is claimed. The control sample
does not justify sweeping claims about validator reliability or security. An additional
family-disjoint sample and independent review are needed for generalization.

## Later experiment plan

| Experiment | Comparison | Required evidence |
|---|---|---|
| Template vs LLM | Matched domain and budget | Validity, cost, diversity, expert realism rubric |
| Mutation | Parent tasks vs variants | Acceptance, distinct signatures, semantic similarity, skill coverage |
| Difficulty | Predicted vs empirical | Success by fixed model/budget; uncertainty and sample sizes |
| Cross-model | Same tasks and budgets | Versioned models, trajectories, per-task paired outcomes |
| Quality filtering | Filtered vs unfiltered | Equal-size data, held-out families, matched training |
| Curriculum | Random vs ordered | Same examples and optimizer budget, learning curves |
| Contamination | Exact, near and family splits | Exact hashes, semantic and structural duplicate audit |
| Reward hacking | Correct vs shortcut submissions | Counterexample/mutation scoring and manual review |
| Generalization | Seen vs held-out families | Family-disjoint evaluation; no feedback optimization |
| Ablation | Disable one component | Matched configurations, paired effects, limitations |

Before real model experiments, preregister configurations, model versions, split policy,
seed lists, exclusion criteria, budgets, and analysis. Report failed runs and uncertainty
alongside results. Curriculum improvement and learnability require actual training and
before/after held-out evaluation. No model claims are made here.


## Schema compatibility hypothesis

**Question:** Can task lifecycle contracts be upgraded without changing the
underlying task artifacts or scoring behavior?

**Hypothesis:** For each of 24 predefined configurations, legacy v0.1, direct v0.2,
and migrated v0.2 validate; the three versions' public input artifacts are byte
identical on the same runtime; direct and migrated v0.2 identity/public documents
match; seven candidate queries produce equal outcomes across versions and match
the expected positive/negative control labels.

**Independent variables:** schema/migration variant, seed, month and query.
**Dependent variables:** validation acceptance, byte/identity/public-contract parity,
and exact score parity. The legacy implementation is the baseline. Seed list and
control strategies are unchanged from the initial SQL pilot; this controls for data
generation rather than introducing new tasks. Report counts by paired configuration
and query. Because the sample is deterministic and all share one family, no p-value
or confidence interval is appropriate. Time is observational, not a scale benchmark.

The compatibility experiment and v2 pilot were executed. See docs/experiment-results.md
and raw JSON. Schema shape support does not establish the feasibility of the five
future professional task generators.

## Multi-family correctness and admission experiment

Research question: can a common schema, deterministic generator registry, executable
scoring layer and validator correctly admit tasks with different professional workflow
structures, while preserving the legacy pilot?

Operational hypothesis: all 16 new families at seeds 0–7 validate, independent oracles
agree with executable references, known incorrect controls are rejected, and exact
content signatures do not collide. Use same-runtime regenerated artifacts and
identical evaluator budget for positive/negative candidates. Variables: family,
domain, seed, candidate strategy. Outcomes: receipt acceptance, reference pass,
negative control fail, duplicate admission and reported lexical template overlap.
The original 24-config pilot and migration comparison are regression baselines.
Explicitly test malformed metadata, rehashed modified reference, incorrect cases,
duplicate admission, invalid receipt and quarantine, file paths, query permissions,
JSON type confusion and trusted execution timeout.

The sample is deterministic and templated. A task variant differs in synthetic data,
not necessarily professional skill. Lexical Jaccard >=0.85 across distinct instruction
families is diagnostic only. No p-value or broad reliability interval is appropriate.
The completed experiment is recorded in docs/experiment-results.md. Future research
must expand family-disjoint sets and independent expert review, evaluate actual agents,
control costs, and separate held-out data before any claims about learnability.

## Exploratory policy experiment design

Research questions: Do the mutation operators preserve correctness and change
public-task content? Can declared difficulty predict complete task success on
different task families? How do bounded, deliberately specialized deterministic
policies behave on identical task membership?

Hypotheses: reseed changes input signatures, row reorder does not change logical
records, context mutation alters text, case expansion/budget mutation preserve
public content; higher heuristic difficulty may correlate with lower completion;
specialist policy coverage differs by family. The experiment tests these
hypotheses with 63 immediate parent-child pairs, a balanced versioned 84-entry
pilot snapshot, and three authored controls (252 outcome rows). No provider
models, training runs or external review are involved. Independent variables:
mutation operator and policy. Dependent variables: canonical correctness,
exact/logical signature change, shared lexical distance, full-pass, partial score,
abstention, action counts and wall timings. Use original public rules control as
the descriptive paired comparison anchor; do not treat the specialist policies
as trained models. Difficulty model excludes whole task-family groups in
prediction folds. Bootstrap resamples family-level mean paired differences,
not individual correlated siblings; naïve Wilson intervals are explicitly
limited. The small procedural sample and open oracle code prevent claims about
model capability, statistical significance or real-world generalization.
Report actual outcome values and grouped categories including unscored outcomes.
Reproduction: docs/agent-evaluation-and-benchmarking.md and scripts/agent_benchmark_experiment.py.

## v0.26.0 additions

Report exact canonical acceptance separately from negative-control coverage.
Use family- and lineage-disjoint registry splits before preparing any training
data. Check public, logical, and full-input identities, then lexical similarity
and optionally externally provided embeddings as diagnostics rather than proof
of no leakage. Feedback-driven improvement consumes train-only baseline scores,
and versioned publication reruns canonical validation; this is not evidence
of learning gains. Compare before/after local LoRA performance only with
held-out execution when an actual local checkpoint and dependencies are present.
The linear factor-only smoke is reported separately from any LLM experiment.
