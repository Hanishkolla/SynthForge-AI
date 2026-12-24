# Command-line contract — v0.2

The CLI prints JSON on stdout for ordinary outcomes; operational errors on stderr.
Exit codes: 0 success, 1 task validation/score/control failure, 2 invalid input or
operational error. The command line detects bundle schema version before validation
and scoring, and refuses unknown/missing/mismatched versions.

| Command | Input | Output |
|---|---|---|
| generate | --seed [--month, --random-orders] or --config; --output | Task ID, schema version and bundle path |
| validate | bundle, optional --report | Structured acceptance/validation checks; v2 digest-bound receipt |
| score | bundle, --sql-file | passed, score, reason |
| schema | public/private/receipt/config/dataset, optional --schema-version | JSON Schema |
| migrate | v0.1 source, --output | New v0.2 task ID and path |
| validate-manifest | manifest JSON | Structural/split check result |
| pilot | --count (1–100), --output, optional --schema-version | Summary and raw report; v2 receipts + manifest on accepted run |
| compatibility | --count (1–100), --output | Version migration parity report |

Default schema is v0.2 on generate, schema and pilot. Legacy variants:
```bash
python -m synthforge generate --seed 7 --schema-version 0.1 --output runs/legacy
python -m synthforge validate runs/legacy
python -m synthforge migrate runs/legacy --output runs/current
python -m synthforge schema public --schema-version 0.1
python -m synthforge pilot --schema-version 0.1 --count 24 --output runs/legacy-pilot
```

Current version:
```bash
python -m synthforge generate --config examples/pilot-config-v2.json --output runs/current
python -m synthforge validate runs/current --report runs/receipt.json
python -m synthforge score runs/current --sql-file examples/solution.sql
python -m synthforge schema private
python -m synthforge pilot --count 24 --output runs/pilot
python -m synthforge validate-manifest runs/pilot/dataset-manifest.json
python -m synthforge compatibility --count 24 --output runs/compatibility
```

Do not combine --config with individual generation flags. Fresh output directories
and receipt file paths are required; validation receipts must be outside bundles.
The manifest validator checks supplied dataset structure and family assignments,
not physical bundle acceptance or global leakage. The pilot writes its manifest
only if all validation/reference/control checks succeed.

Validation, migration, scoring, receipt and dataset commands are researcher-facing,
not agent tools. No REST endpoints exist yet.
