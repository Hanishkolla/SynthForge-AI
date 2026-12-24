# Contributing

1. Create a branch and keep each contribution focused on one change.
2. Install Python 3.11+ and run `python -m pip install -e .` in a virtual environment.
3. Run `python -m unittest discover -s tests -v` before and after changes.
4. Run `python -m synthforge pilot --count 24 --output runs/new-pilot`.
5. When modifying schemas, regenerate the proper versioned JSON Schema export
   (`python -m synthforge schema public/private/receipt/config/dataset`, with one
   kind per invocation; add `--schema-version 0.1` for legacy public/private
   exports). Increment schema/generator version when semantics change. Run
   `python -m synthforge compatibility --count 24 --output runs/new-compatibility`
   to check version parity; do not silently rewrite legacy examples.
6. Include an independent oracle and meaningful negative controls for new task families.
7. Provide actual logs for new research results; do not invent benchmark or test counts.
8. Keep credentials, private external data, and local runs out of Git. Do not publish
   future held-out benchmark evaluator files. Document limitations.

Optional dev tooling: `python -m pip install -e ".[dev]"` enables pytest and Ruff.
The verified test command uses unittest; pytest/Ruff were not installed or executed in
the development environment.


## Catalog families

Each new registered family must define synthetic, deterministic artifacts, clearly
specified instructions and an oracle independent from the reference implementation.
Add intentional edge cases and known incorrect controls that fail before admission.
Test exact regeneration and seed variation. Run both the prior suite and
`python -m synthforge suite --count-per-family 1 --output runs/new-catalog-smoke`;
then run the full seed sample. Do not add untrusted code execution to the current
trusted runner. Use a separate new generator version for changed published semantics.
