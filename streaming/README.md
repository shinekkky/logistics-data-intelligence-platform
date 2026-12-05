# Streaming

Status: **Planned** — no Kafka or Flink implementation exists in Batch 0.

- `producers/`: Python event producers and replay tools (Batch 5).
- `kafka/`: Topic definitions, event schemas, version rules, and local initialization (Batch 5).
- `flink/`: Event-time jobs, watermarks, windows, keyed state, checkpoints, and sinks (Batch 6).

The streaming path must use the regulated business event definitions and must not duplicate
offline metric logic with a different definition. Event IDs are idempotency keys. End-to-end
delivery guarantees will be documented only after fault-injection tests in Batch 6.

No event broker is running and no event schema is implemented in Batch 0.
