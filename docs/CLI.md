# Command-line contract

Commands return JSON on stdout for ordinary outcomes and operational errors on stderr.
The exit code is 0 for successful operation, 1 for task validation/score/control failure,
or 2 for invalid input or local operational error.

| Command | Input | Output |
|---|---|---|
| generate | --seed, --month, --random-orders, --output | ID and bundle/public paths |
| validate | bundle directory | task_id, accepted, named check results |
| score | bundle directory, --sql-file | passed, score, reason |
| schema | public or private | JSON Schema |
| pilot | --count (1–100), --output | summary; full report stored as report.json |

Examples:
```bash
python -m synthforge generate --seed 8 --month 2024-02 --random-orders 0 --output runs/leap
python -m synthforge validate runs/leap
python -m synthforge schema public
python -m synthforge pilot --count 24 --output runs/pilot
```
Generate/pilot commands refuse existing output paths to preserve prior work.
The validator and scorer are researcher-facing and require the full bundle. No REST
endpoints exist yet; API documentation will be created with the API implementation.
