# Data Quality

Status: **Planned** — the eight quality dimensions are designed, not implemented.

- `rules/`: Versioned rule definitions and thresholds (Batch 7).
- `checks/`: Rule execution, result persistence, and publish gates (Batch 7).
- `reports/`: Diagnostic reports and aggregation templates (Batch 7).

Planned dimensions:

1. Completeness
2. Uniqueness
3. Validity
4. Consistency
5. Accuracy
6. Timeliness
7. Distribution / Volume anomaly
8. Referential integrity

A failed mandatory check must prevent publication of the affected partition. Quality rules must
produce traceable failing samples, not only aggregate percentages. No checker or report generator
exists in Batch 0.
