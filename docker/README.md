# Docker Environment

Status: **Planned** — no Dockerfile or Compose stack is implemented in Batch 0.

The local environment will be introduced incrementally:

| Batch | Planned services | Notes |
| --- | --- | --- |
| 1 | MySQL | Source schema and synthetic data |
| 3–4 | Spark, Hive Metastore, HDFS | Batch warehouse path |
| 5–6 | Kafka, Flink | Event and stream path |
| 10 | Airflow | Batch orchestration |
| 11 | API/dashboard runtime | Read-only data services |

Rules:

- Pin versions only after they are actually validated.
- Keep ports bound to localhost by default and avoid public exposure.
- Mount generated data in ignored host directories; do not bake secrets into images.
- Set explicit CPU/memory limits for local Spark/Flink services.
- Batch 0 intentionally does not install or start any of these services.
