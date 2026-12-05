# Configuration

Status: **Planned** — no runtime application configuration is implemented in Batch 0.

This directory will hold non-secret, versioned configuration such as:

- synthetic data scale, date ranges, and random seed;
- batch watermark and partition settings;
- source-to-ODS table mappings;
- data-quality thresholds and rule switches;
- API pagination and query limits.

Rules:

1. Secrets and machine-specific values belong in `.env` or a local uncommitted file.
2. Only `.env.example` with blank placeholders may be committed.
3. Configuration schemas must be validated by tests before production use.
4. Environment-specific configuration must not be hard-coded in ETL jobs or DAGs.

No database connection, pipeline configuration, or credential is active in Batch 0.
