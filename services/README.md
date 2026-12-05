# Data Services

Status: **Planned** — no API or dashboard implementation exists in Batch 0.

- `api/`: FastAPI read-only ADS endpoints, validation, limits, and OpenAPI contracts (Batch 11).
- `dashboard/`: Business overview, route operations, exception monitoring, and schedule monitoring
  views (Batch 11).

Services consume governed ADS outputs, not raw source tables. They must enforce date ranges,
row limits, authentication/authorization boundaries appropriate to the local environment, and
consistent error responses. Percentage calculations should come from the governed metric layer
whenever possible.

No service or user interface is running in Batch 0.
