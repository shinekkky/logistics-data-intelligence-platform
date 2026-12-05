# AI Data Development Assistant

Status: **Planned** — no AI code, index, prompt, or evaluation exists in Batch 0.

- `sql_assistant/`: Grounded Text-to-SQL orchestration (Batch 8).
- `rag/`: Metadata/document indexing and retrieval with FAISS (Batch 8).
- `sql_review/`: Deterministic table/column/permission/dialect checks (Batch 8).
- `quality_diagnosis/`: Evidence-based quality anomaly explanations (Batch 9).
- `analysis/`: Governed ADS metric summaries (Batch 9).
- `evaluation/`: SQL and diagnosis evaluation datasets and reports (Batch 8–9).

Safety boundaries:

- LLM output is a candidate, never auto-executed DDL/DML.
- Only allow-listed, read-only schemas and bounded queries are permitted.
- API keys stay in environment variables; personal and credential data never go into prompts.
- Quality facts and metric values come from deterministic systems, not model invention.

No AI provider, embedding model, model version, or evaluation result is claimed in Batch 0.
