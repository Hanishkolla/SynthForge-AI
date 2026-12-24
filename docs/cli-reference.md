# CLI reference — v0.7.0

Commands print JSON to stdout. Exit codes: 0 successful, 1 validation/score/control
failure, 2 invalid operational input. Use fresh output paths.

| Command | Input | Output |
|---|---|---|
| catalog | none | 17 registered families and submission kinds |
| generate | --seed --family (optional), --output; original pilot also --config | Task ID/schema/bundle |
| validate | bundle, optional --report | Checks and receipt (current schema) |
| score | bundle, one of --sql-file, --python-file, --json-file | Score, pass status, points/cases on catalog |
| suite | --count-per-family, --seed-start, repeated --family, --output | Catalog report, manifest, accepted/quarantine bundles, receipts |
| schema | public/private/receipt/config/dataset; --schema-version | JSON Schema |
| migrate | legacy v0.1 bundle, --output | Validated non-destructive upgraded bundle |
| validate-manifest | manifest JSON | Structural and within-manifest split result |
| pilot | --count, --output, --schema-version | Original SQL pilot report |
| compatibility | --count, --output | Original pilot v0.1/v0.2 migration parity |

Explicit --trusted-python required for Python scoring. It is not security isolation.
Only run your personally trusted local submissions; never autonomous code. Scoring
first validates the source bundle. The JSON report family uses --json-file and SQL
families use --sql-file. The original SQL pilot accepts --month / --random-orders and
--schema-version 0.1. New family generators use seed-only configuration; no silent
conversion of legacy config. --config is the original v0.2 pilot JSON config.

Examples:
```bash
python -m synthforge catalog
python -m synthforge generate --seed 8 --family data.schema_evolution --output runs/etl
python -m synthforge validate runs/etl --report runs/etl-receipt.json
python -m synthforge score runs/etl --python-file runs/etl/private/reference.py --trusted-python
python -m synthforge suite --count-per-family 8 --output runs/catalog
python -m synthforge validate-manifest runs/catalog/dataset-manifest.json
```

For current/legacy schema contracts and migration see task-schema-v2.md. No REST API exists.
