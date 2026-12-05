# Ingestion

Status: **Planned** — no ingestion code exists in Batch 0.

- `batch/`: MySQL extraction, watermark management, ODS landing, and source reconciliation
  (Batch 1–4).
- `streaming/`: event capture and publishing adapters (Batch 5).

Ingestion must record batch IDs, source watermarks, row counts, and failure status. It must not
perform warehouse-level business aggregation. Secrets are supplied through environment variables
and never committed.

The directory intentionally contains no generator or pipeline implementation yet.
