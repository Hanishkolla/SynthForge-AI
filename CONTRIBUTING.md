# Contributing

1. Create a branch and work on one milestone at a time.
2. Install Python 3.11+ and run `python -m pip install -e .` in a virtual environment.
3. Run `python -m unittest discover -s tests -v` before and after changes.
4. Run `python -m synthforge pilot --count 24 --output runs/new-pilot`.
5. When modifying a schema, regenerate its JSON Schema with `python -m synthforge schema public`
   and `python -m synthforge schema private`. Increment schema/generator version when needed.
6. Include an independent oracle and meaningful negative controls for new task families.
7. Provide actual logs for new research results; do not invent benchmark or test counts.
8. Keep credentials, private external data, and local runs out of Git. Do not publish
   future held-out benchmark evaluator files. Document limitations.

Optional dev tooling: `python -m pip install -e ".[dev]"` enables pytest and Ruff.
The verified test command uses unittest; pytest/Ruff were not installed or executed in
the development environment.
