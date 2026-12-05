# SQL Assets

Status: **Planned** — no SQL implementation exists in Batch 0.

Planned layout:

- `source/` — MySQL source DDL, constraints, indexes, and seed/reference data (Batch 1);
- `ods/` — Hive external tables aligned to source tables (Batch 2/4);
- `dim/` — conformed dimensions, surrogate keys, and SCD definitions (Batch 2);
- `dwd/` — cleaned facts, event facts, and daily snapshots (Batch 2/3);
- `dws/` — reusable daily aggregates (Batch 2/3);
- `ads/` — application metrics and monitoring outputs (Batch 2/3).

Every SQL file must have an owner batch, table grain, source, partition, and idempotency note.
SQL is not considered implemented until it has been executed and tested in the corresponding batch.
