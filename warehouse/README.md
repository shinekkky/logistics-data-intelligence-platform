# Warehouse Implementation

Status: **Planned** — no Spark job, Hive DDL, or model implementation exists in Batch 0.

- `spark/`: Spark/Spark SQL batch jobs, shared transformations, and job configuration (Batch 3).
- `hive/`: Hive databases, external table DDL, partition management, and smoke checks (Batch 4).
- `models/`: Versioned model contracts for layers, grains, business keys, and metrics (Batch 2+).

Design references:

- [Warehouse design](../docs/warehouse_design.md)
- [Data dictionary](../docs/data_dictionary.md)

Batch 0 records intended design only. No warehouse table has been created.
