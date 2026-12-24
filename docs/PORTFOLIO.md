# Portfolio and interview guide

## Verified resume-ready bullets (only use if you can explain and reproduce)

- Built SynthForge AI, a Python research prototype spanning six professional domains, with seeded generation, independent ground truth, executable validation and content-addressed task versioning.
- Revalidated 404 synthetic task IDs (380 catalog plus 24 legacy), including 32 catalog family byte-identical replays; distinguished 326 distinct public and 310 logical signatures from related variants.
- Designed 8 mutation operators, family/ancestry split auditing, 248 adversarial wrong-submission controls, and a train-only dataset improvement loop.
- Implemented local FastAPI research dashboard, persisted background jobs, six public dataset export formats and reproducible fixed-policy benchmarks; ran controlled curriculum, generalization and ablation studies with negative results documented.

Do not claim research publication, real-world company adoption, a production-grade sandbox, actual LLM training gains, cross-model performance, 404 independent workflows or expert-reviewed realism. Describe this as a personal project rather than employment experience.

## Interview prompts and discussion points

1. **Why separate public tasks from private evaluators?** Agent access boundaries and benchmark leakage; hashed contracts and canonical replay.
2. **Why generate oracle and executable reference separately?** Prevent reference-only circular validation; independent expected-output construction and wrong-solution controls.
3. **What is task identity versus source content?** Recipe and lineage ID; public hash/logical signature; related variants may share content.
4. **What do negative controls demonstrate?** Specific bugs are rejected, not universal robustness; explain public-example memorization ablation.
5. **How do you prevent train/test contamination?** family and transitive ancestry groups, exact/logical input signatures, lexical review; external contamination remains unknown.
6. **What did curriculum learning show?** Random and easy-to-hard tied on format routing; no LLM benefit established.
7. **Why zero held-out policy full passes?** Hand-authored policy coverage is narrow; floor means tightened budgets comparison cannot show robustness.
8. **How would you scale?** Profile per-stage latency, bounded queue, atomic registry, process-isolated workers, separate storage; validate 10k capacity instead of claiming it.
9. **How do you test reward hacking?** Controlled malformed/incorrect candidates, strict JSON, hidden cases, SQL constraints and no trust fallback.
10. **What does Docker prove?** Nothing until live tests run on capable host; host Python controls are trusted only.
11. **What is the difference between a proxy and actual training?** CPU softmax predicts output kind; low-rank linear smoke updates factors; local LLM path is optional and pending.
12. **How can someone reproduce results?** Use seed/recipe, dataset hashes, version manifest, recorded configs and scripts; same runtime yields byte matches.
