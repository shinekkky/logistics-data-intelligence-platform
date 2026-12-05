# Scripts

Status: **Planned** — this directory contains no executable project script in Batch 0.

Future scripts will provide explicit, documented entry points for:

- initializing the local source database (Batch 1);
- generating reproducible synthetic freight and passenger data (Batch 1);
- validating source constraints and data relationships (Batch 1);
- rebuilding a warehouse date range (Batch 3);
- creating Hive databases and external tables (Batch 4);
- producing Kafka events (Batch 5);
- running quality checks (Batch 7);
- building and querying the local RAG index (Batch 8).

Guidelines:

- Scripts accept explicit paths and date ranges; do not hide destructive actions.
- No real credentials, personal data, or production endpoints may be committed.
- Data generation must be seed-driven and must not be described as real business data.
- Batch 0 deliberately does not include a data generator or database connection script.
