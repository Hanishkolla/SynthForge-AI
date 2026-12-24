# SynthForge AI: A Reproducible Framework for Synthetic Professional Task Generation, Validation and Agent Evaluation

**Technical research report | v0.35.0 | 24 December 2026**

Prepared for Hanish Kolla's research engineering portfolio. This is a project report, not a peer-reviewed publication.

## 1. Abstract

We present SynthForge AI, a local research framework for reproducible generation, validation, mutation and evaluation of synthetic professional tasks. It separates public instructions and artifacts from private executable evaluation evidence, reconstructs seeded task recipes before admitting tasks, and records versioned results. The final collection comprises 380 validated catalog task IDs across 32 catalog families and six professional domains, plus 24 original SQL pilot tasks (404 IDs overall). Related variants deliberately reuse information; there are 326 distinct public content fingerprints and 310 distinct logical fingerprints among the catalog IDs. The results demonstrate reproducible executable correctness and controlled rejection behavior, not real-world realism or LLM learning gains. A held-out family policy experiment, equal-budget CPU instruction-routing curriculum study and matched gate ablations illustrate how to evaluate and report both positive and negative results. A local authenticated dashboard and REST API support inspection, generation, mutation, evaluation and export.

## 2. Introduction

Synthetic tasks can expose agents to structured workflows with controllable variation. Generating descriptions alone is insufficient: the task must be solvable, its solution must be independently checkable, and its evaluation data must be isolated from training. Hand-authored template families offer strong reproducibility at the cost of breadth and realism. SynthForge deliberately adopts this trade-off to make correctness failures visible before improving task diversity or training a model.

## 3. Problem statement

We investigate: (RQ1) Can seeded workflows be admitted consistently with executable ground truth? (RQ2) Can mutation produce useful variation without breaking validation? (RQ3) Can lineage, split audits and negative candidates reveal leakage and grader shortcuts? (RQ4) Does curriculum order improve a small trainable routing proxy under equal update budgets? (RQ5) Do fixed public policies generalize to unseen families and constraints? Each question has a measurable local control, but actual model learning and ecological validity remain separate future experiments.

## 4. Related work

Self-Instruct [1] studies synthetic instruction data for aligning language models; SynthForge instead starts from procedural professional-task contracts with executable oracles. Spider [2] motivates cross-domain SQL generalization through held-out schemas; our SQL fixtures are generated, much smaller, and not comparable to Spider's benchmark scores. SWE-bench [3] evaluates code changes against real repository issues; our function-level repairs and public starter tests are explicitly simpler. Curriculum learning [4] motivates comparing ordered and randomized samples under fixed budgets. LoRA [5] motivates the optional frozen-base adapter workflow; the verified CPU smoke is a linear factor optimization, not an application of LoRA to an actual language model. None of these datasets or pretrained models was copied or downloaded to make the reported dataset.

## 5. System architecture

A typed generator maps family and seed to an independent expected-output construction, public artifacts and an executable reference. A public/private contract binds file hashes, budget, task ID and lineage. Admission reconstructs the canonical recipe, checks inventory and SHA-256 integrity and executes the reference and negative controls. A content-addressed registry publishes immutable snapshots, enforces split continuity and supports rollback. A public-only workspace exposes allowed artifact reads to agent policies. The evaluator applies read-only SQL, strict JSON or trusted Python scoring; arbitrary candidate Python requires explicitly available Docker isolation. SQLite experiment tracking stores immutable configurations, outcomes and events. The dashboard is a local read/write client to authenticated, bounded background jobs and public export endpoints.

## 6. Synthetic task generation methodology

The six domains are data analytics, software engineering, data engineering, DevOps reliability, document intelligence and AI engineering. The catalog includes six SQL families, five software, five data engineering, five reliability, five document and five AI root families (31), and one composed report family. A separately versioned original SQL pilot adds one direct family. SQL uses deterministic SQLite fixtures and independently calculated expected rows; code repair uses public examples and private cases; JSON reports use exact typed expectations. Seeds produce synthetic records, not professional or private customer data. Public artifacts include CSV, JSON, SQLite, synthetic text and code starters. Difficulty levels are generator heuristics, not calibrated ability measurements.

## 7. Task mutation methodology

Eight operators cover reseeding, SQL row order, case expansion, context variation, budget tightening, declared input permutations, distractor insertion and invoice layout changes. Replays derive the same child identity from parent recipes. A composite report requires two separately validated distinct JSON families; both parent IDs are retained. No-op and invalid operators are rejected. Mutated and composed tasks are dependent observations, not new independent workflows. Train-only feedback publishes four novel additions and three stronger private-case replacements; evaluation families are not used for optimization.

## 8. Validation methodology

The canonical gate checks typed contract pairing, exact file inventory, artifact hashes, deterministic recipe reconstruction, trusted reference correctness, negative controls and public/private boundaries. Candidate code supplied externally is never treated as trusted Python. Strict JSON rejects duplicate keys, unexpected structures, type substitutions, nonfinite constants and excess bytes. The split audit blocks task identity, family and transitive ancestry overlap, structural duplicates and identical input sets; lexical similarities are review flags, not proof of semantic equivalence. Full-release aggregate inventories record IDs and fingerprints but are not a single split-safe training dataset. The separated 16/6/10 snapshot is the SFT example.

## 9. Evaluation methodology

Attempted, scored, fully correct, abstained and other unscored outcomes are distinguished. Full pass is evaluated over all attempts, so abstentions are not silently dropped. Fixed public rules, SQL preview and DevOps rules are deterministic controls, not LLMs. Agent events contain ordered bounded operations; benchmarking uses paired membership, family-level exploratory bootstrap intervals where justified, provenance and observed usage fields when provided. Provider adapters have mock integration evidence only. Human realism reviews and embeddings are supported as external inputs but not supplied for this release.

## 10. Experimental setup

The experiments ran locally on Linux with Python 3.12, SQLite, Pydantic and optional FastAPI, Uvicorn and PyArrow. The final catalog revalidation covered all 380 catalog IDs and 24 legacy task bundles. The curriculum study trained a small hashed-feature softmax classifier on public instructions/context, predicting output format labels from the public contract. It used 16 train, 6 validation and 10 family-disjoint evaluation records, five initial seeds, five epochs, learning rate 0.3, 80 training updates per replicate and three schedules: random, easy-to-hard and hard-to-easy. Each schedule used the same examples and initial weights per seed. Evaluation labels were not used during fitting. This controlled proxy does not solve tasks. No LLM checkpoint, live provider key or working Docker runtime was available.

## 11. Actual experimental results

| Measurement | Observed |
|---|---:|
| Root catalog tasks in the three catalog expansion releases | 248/248 accepted |
| Incorrect root solution controls | 544/544 rejected |
| New catalog IDs in generalization and ablation studies | 42 |
| Cumulative catalog ID validation | 380/380 |
| Legacy SQL pilot validation | 24/24 |
| Distinct public/logical fingerprints | 326 / 310 |
| Representative family replays, file hashes | 32/32 identical |
| Injected cross-split contamination pairs | 4/4 blocked |
| Incorrect adversarial probes | 248/248 rejected |
| Low-rank linear validation MSE | 0.281835 → 0.017655 |
| Final catalog validation latency (local) | median 107.82 ms; p95 171.36 ms |
| Trajectory export | 108 records |

The paired benchmark evaluated 84 tasks with each fixed policy: public rules 12/84 full passes, SQL preview 16/84 and DevOps rules 12/84. These 252 executions are not cross-LLM scores. Zero live provider calls and zero language-model training runs were observed.

### Curriculum outcome

| Ordering | Mean held-out routing accuracy | Range over 5 paired seeds |
|---|---:|---:|
| Random | 100% | 100–100% |
| Easy-to-hard | 100% | 100–100% |
| Hard-to-easy | 96% | 80–100% |

Easy-to-hard did not outperform random order. Because these seeds share only ten evaluation items and repeated procedural templates, the ranges are descriptive, not independent-sample confidence intervals. The label is a public output contract field and the feature excludes that field; this is a limited format-routing proxy, not model reasoning, task success or proof of curriculum benefit.

## 12. Ablation studies

We disabled specific gates only in diagnostic comparisons, not in production admission. On 16 matched valid/corrupted pairs (32 candidates), no validation would admit all 16 corrupted artifacts; canonical validation admitted 16 valid and zero corrupt. Reusing roots without mutation produces no new content, while reseeding 16 roots produced 16 validated new exact and logical signatures relative to their parents. On four Python repair tasks, authored candidates memorizing every public case passed four of four public-only harnesses but zero of four complete harnesses. The controls isolate specific mechanisms; the samples do not estimate natural corruption or reward-hacking prevalence, and there is no training comparison between unfiltered and validated LLM datasets.

## 13. Failure analysis

The first 80-task dataset quality run exposed one exact public duplicate, which was quarantined even though its executable reference passed; a second independently seeded public record corrected the generator and the final 80-task rerun admitted all tasks. One advanced permutation was a no-op and was rejected. In the 248 authored reward probes, 20 received partial credit but none passed fully. Fixed policies intentionally abstain or fail when their rule coverage is absent. The zero held-out successes are informative: the baseline policies are poor general-purpose solvers, and a more general approach is required. These results should not be described as benchmark superiority.

## 14. Generalization analysis

We compared distinct new seeds from eight training-family templates (16 tasks), ten unseen family tasks and paired tighter-budget variants of those ten tasks. All three policies achieved 2/16 on the new-seed set, 0/10 on unseen families and 0/10 after tightening held-out budgets. The paired constraint comparison has zero pass difference with a degenerate descriptive family-bootstrap interval [0,0], caused by floor performance, not proof of robustness. Different family composition confounds cross-group comparisons; the policies are hand-written rather than trained. Novel execution environments and actual model generalization were not tested.

## 15. Limitations

Procedural templates are public and correlated; 404 IDs are not 404 independent tasks. External experts have not rated realism, and semantic embedding contamination checks were not actually run. Environment bytes may differ across SQLite/runtime versions. Local Python execution is trusted-only; live Docker was unavailable. Provider endpoints were mock-tested, not observed against real models. CPU routing and linear optimization are not language-model fine-tuning. API is single-worker and loopback-only; measured throughput is not a 10,000-task scaling claim. A real Chromium executable was missing; the API and Node DOM-adapter client flow were tested, but visual layout and end-to-end browser rendering remain to verify. Dependency consistency passed, but an external vulnerability advisory scan was not run. The release is not published remotely because a GitHub repository was not connected.

## 16. Future work

Run the Docker isolation and dependency audit on a capable host; visually verify responsive dashboards in Chrome; publish the source and internal evidence as appropriate. Gather expert review and external embeddings, build repository-level and novel environment tasks, train matched small local open-weight models on fixed random/ordered and filtered/unfiltered corpora, then perform held-out executable evaluation with budgets and contamination controls. Increase task generation only after measuring admission and independent-family coverage. Report uncertainty at the family or workflow level, rather than treating seed siblings as independent.

## 17. Conclusion

SynthForge demonstrates a reproducible synthetic task research workflow with deterministic task generation, canonical validation, controlled mutation, lineage, versioning and an executable evaluation pipeline. The strongest evidence is the validation, replay and matched negative-control results. The weakest evidence is real professional realism and general-purpose model behavior; the failed held-out policy comparisons and inconclusive curriculum improvement make these next research priorities explicit. The code, source reports, datasets, reproduction guide and limitations accompany this report.

## 18. References

[1] Wang, Y., et al. (2023). Self-Instruct: Aligning Language Models with Self-Generated Instructions. ACL. https://arxiv.org/abs/2212.10560

[2] Yu, T., et al. (2018). Spider: A Large-Scale Human-Labeled Dataset for Complex and Cross-Domain Semantic Parsing and Text-to-SQL Task. EMNLP. https://aclanthology.org/D18-1425/

[3] Jimenez, C. E., et al. (2024). SWE-bench: Can Language Models Resolve Real-World GitHub Issues? ICLR. https://arxiv.org/abs/2310.06770

[4] Bengio, Y., Louradour, J., Collobert, R., & Weston, J. (2009). Curriculum Learning. ICML. https://doi.org/10.1145/1553374.1553380

[5] Hu, E. J., et al. (2022). LoRA: Low-Rank Adaptation of Large Language Models. ICLR. https://arxiv.org/abs/2106.09685

## Reproduction and evidence

See docs/setup-and-reproduction.md and docs/benchmark-card.md. Raw files in reports/research-release-* and the cumulative research archive contain all experiment outcomes, actual test logs, performance measurements, split artifacts and release manifests. Related-work references are background only; all numeric findings in this report are from the local project's own experiments.

Final test evidence: 414 discovered, 413 passed, zero failed and one live-Docker skip. Forty new meaningful release tests passed.
