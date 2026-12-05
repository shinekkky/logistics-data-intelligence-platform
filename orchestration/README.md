# Orchestration

Status: **Planned** — no Airflow installation or DAG exists in Batch 0.

- `dags/`: Batch DAGs, dependency definitions, and shared operators (Batch 10).

Planned batch flow:

```text
source extraction / ODS
  -> dimensions and DWD
  -> DWS
  -> ADS
  -> required quality gates
  -> reporting / publication
```

DAGs must be parameterized by business date or data interval, support retries and backfills, and
avoid duplicate side effects. Airflow orchestrates work; it does not implement data computation.
