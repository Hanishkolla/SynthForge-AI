# Exported contract schemas

The two top-level JSON Schemas are the original v0.1 contracts and are retained
byte-for-byte. The five schemas in v0.2/ cover the current public/private task,
validation receipt, pilot configuration, and dataset manifest.

Regenerate from the repository root:

```bash
python -m synthforge schema public --schema-version 0.1
python -m synthforge schema private --schema-version 0.1
python -m synthforge schema public
python -m synthforge schema private
python -m synthforge schema receipt
python -m synthforge schema config
python -m synthforge schema dataset
```

JSON Schema validates document shape; cross-field invariants additionally run in
Pydantic and the versioned pilot validator. See docs/task-schema-v2.md.
