# Logistics Data Intelligence Platform

> **Project status: Batch 0 complete — project scaffold and design documents only.**
> Business data generation, warehouse ETL, streaming pipelines, data-quality execution,
> AI features, APIs, dashboards, scheduling, and evaluation are **Planned**, not implemented.
>
> 一个面向数据仓库开发、大数据平台开发与 AI 数据研发方向的个人工程实践项目。
> 当前仅完成项目初始化与设计文档，尚未实现任何物流业务链路。

## 1. Project Overview

Logistics Data Intelligence Platform is a personal, reproducible engineering project that
models a logistics company operating both domestic freight and passenger transport. The
long-term goal is to build an end-to-end data platform that covers operational source data,
batch and streaming data warehouses, data-quality governance, task orchestration, AI-assisted
data development, and business-facing analytics.

This repository is **not** a production system and does **not** claim production-scale
experience. It uses synthetic, reproducible data and local or single-node development
environments. The project is organized into incremental batches so that every capability can
be designed, implemented, tested, and evaluated openly.

### Current status

| Area | Status | Notes |
| --- | --- | --- |
| Repository scaffold | **Complete (Batch 0)** | Directory conventions, engineering metadata, core documentation |
| Documentation baseline | **Complete (Batch 0)** | Architecture, requirements, dictionary, warehouse design, decisions, plan |
| Foundation tests | **Complete (Batch 0)** | Structure, documentation, and secret/config checks only |
| Business source database and synthetic data | **Planned (Batch 1)** | No source schema or generator exists yet |
| Offline warehouse modeling | **Planned (Batch 2)** | No Hive/Spark DDL or ETL exists yet |
| Spark batch ETL and Hive/HDFS storage | **Planned (Batch 3–4)** | Not implemented |
| Kafka and Flink streaming pipeline | **Planned (Batch 5–6)** | Not implemented |
| Data-quality execution and reports | **Planned (Batch 7)** | Governance dimensions are designed only |
| AI SQL Assistant and RAG | **Planned (Batch 8)** | No AI service code, index, or evaluation exists |
| AI quality diagnosis | **Planned (Batch 9)** | Not implemented |
| Airflow orchestration | **Planned (Batch 10)** | Not implemented |
| Data services and dashboard | **Planned (Batch 11)** | Not implemented |
| Integrated validation and delivery | **Planned (Batch 12)** | Not implemented |

**Scope boundary:** Batch 0 intentionally contains no data generator, no fake event stream, no
ETL job, no AI feature, no database connection, and no production-scale performance claim.

## 2. Business Background

The simulated company operates two related but distinct businesses:

- **Freight transport (货运):** business customers submit orders for cargo movement. Orders are
  split into one or more waybills, vehicles and drivers are assigned, tracking events are
  reported during transport, proof of delivery closes the operational flow, and payments are
  settled.
- **Passenger transport (客运):** passengers search schedules, purchase tickets, pay, pass
  check-in, and board. Schedules can be delayed or cancelled; tickets can be refunded or changed.

The two domains share geography, routes, vehicles, organizations, and calendars, but they have
different business keys, event lifecycles, and metrics. The warehouse keeps shared conformed
dimensions while preserving domain-specific detail.

### Why both domains are modeled

Modeling both businesses creates realistic data-platform problems:

- many-to-one and one-to-many relationships across orders, waybills, tickets, and tracking data;
- late-arriving, corrected, and out-of-order events;
- cancellations, refunds, changes, exceptions, and delayed delivery;
- conformed dimensions across domains with different natural keys;
- batch and streaming metrics that must reconcile;
- ambiguous business definitions that require a governed metric layer.

中文说明：物流企业同时经营货运与客运。两类业务共享城市、线路、车辆和组织等维度，但订单、
运单、车票、班次的生命周期和指标口径不同，因此项目不会为了简化数据生成而抹平这些关系。

## 3. Core Capabilities

| Capability | Description | Status |
| --- | --- | --- |
| Freight and passenger data management | Relational source model and reproducible synthetic data | Planned — Batch 1 |
| Offline data warehouse | ODS, DIM, DWD, DWS, and ADS layers | Planned — Batch 2–4 |
| Spark / Hive batch processing | Spark SQL and DataFrame transformations over Parquet/HDFS | Planned — Batch 3–4 |
| Kafka / Flink real-time processing | Event ingestion and event-time stream metrics | Planned — Batch 5–6 |
| Data-quality governance | Multi-dimensional rules, check execution, reports, alert-ready output | Planned — Batch 7 |
| Scheduling and operations | Airflow DAGs, retries, SLAs, and run metadata | Planned — Batch 10 |
| AI SQL Assistant | Metadata-grounded Text-to-SQL with validation | Planned — Batch 8 |
| RAG data knowledge base | Retrieval over governed metadata and documents | Planned — Batch 8 |
| AI data-quality diagnosis | LLM-assisted explanation of quality anomalies with evidence | Planned — Batch 9 |
| Business analytics service | FastAPI endpoints and a dashboard over ADS tables | Planned — Batch 11 |

Only the scaffold, documentation, configuration, and foundation tests in this repository are
implemented today.

## 4. System Architecture

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│                              Data Sources                                   │
│  Freight: customers, orders, details, waybills, vehicles, drivers, routes,  │
│           tracking, payments, exceptions                                   │
│  Passenger: passengers, orders, tickets, schedules, routes, stations,       │
│             check-ins, refunds, changes, vehicles                           │
└───────────────┬───────────────────────────────────────┬─────────────────────┘
                │ batch / CDC-style extraction          │ business events
                ▼                                       ▼
┌──────────────────────────────┐          ┌───────────────────────────────────┐
│ Batch Ingestion              │          │ Kafka Topics                      │
│ (Planned: Python + MySQL)    │          │ (order, tracking, ticket, checkin)│
└───────────────┬──────────────┘          └────────────────┬──────────────────┘
                ▼                                          ▼
┌──────────────────────────────┐          ┌───────────────────────────────────┐
│ Hive / HDFS / Parquet        │          │ Flink                             │
│ ODS → DIM → DWD → DWS → ADS  │◄─────────│ event time, watermark, window,    │
│ (Planned: Spark + Spark SQL) │  reconcile│ state, checkpoint                │
└───────────────┬──────────────┘          └────────────────┬──────────────────┘
                │                                          │
                ▼                                          ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Data Quality · Orchestration · Metadata · AI-assisted Development          │
│ (All Planned: quality rules, Airflow, RAG, Text-to-SQL, diagnosis)          │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│ Data Services: FastAPI endpoints, dashboards, governed ADS consumption      │
│ (Planned)                                                                   │
└─────────────────────────────────────────────────────────────────────────────┘
```

The source layer will be modeled in MySQL. Batch ingestion will land source-aligned data in
ODS; Spark will build dimensions and facts; Hive will manage external Parquet tables on HDFS;
Kafka and Flink will provide the real-time path; Airflow will orchestrate batch dependencies;
data-quality and AI services will read governed metadata rather than inventing schema context.

Detailed design: [docs/architecture.md](docs/architecture.md).

## 5. Technology Stack

| Technology | Role in this project | Status |
| --- | --- | --- |
| Python 3.11+ | Synthetic data generation, auxiliary processing, tests, services | Tooling only in Batch 0 |
| MySQL | Transactional source database for both business domains | Planned |
| Apache Spark / Spark SQL | Batch transformation and warehouse ETL | Planned |
| Apache Hive | Warehouse table and metadata management | Planned |
| Apache Parquet | Columnar storage for warehouse tables | Planned |
| Apache Kafka | Event transport for real-time domain events | Planned |
| Apache Flink | Event-time stream processing and real-time metrics | Planned |
| Apache Airflow | Batch DAG scheduling, retries, and dependency control | Planned |
| FastAPI | Read-oriented analytics and AI service APIs | Planned |
| LLM API | Natural-language understanding and SQL generation | Planned |
| FAISS | Local vector index for RAG metadata retrieval | Planned |
| pytest | Automated tests | **Implemented in Batch 0** |
| Ruff | Python linting and formatting checks | **Implemented in Batch 0** |

The stack deliberately avoids duplicate components. For example, Spark SQL is the batch
transformation engine, Hive is the catalog/table layer, and Parquet is the file format; they are
complementary rather than redundant. FAISS is selected as the single initial vector index, so
Chroma is not also introduced.

Version compatibility has **not** been validated for Spark, Flink, Kafka, Airflow, Hive, or the
LLM provider. Compatible versions will be selected and recorded after the corresponding local
environment is built. Batch 0 only verifies Python tooling.

See [docs/technical_decisions.md](docs/technical_decisions.md).

## 6. Business Domains

### Freight domain

- **Parties and resources:** freight customers, drivers, vehicles, operating organizations.
- **Commercial flow:** freight orders and order detail lines, payments and settlement state.
- **Operational flow:** waybills, planned/actual pickup and delivery, tracking events, exceptions.
- **Reference data:** freight routes connecting origin and destination cities.

Key relationships: one freight order has one or more detail lines and may produce one or more
waybills; one waybill has many tracking events; exceptions can affect a waybill and therefore its
parent order; payments can reference an order and optionally a waybill.

### Passenger domain

- **Parties:** passenger profiles, passenger orders, tickets.
- **Operations:** schedules, routes, stations, passenger vehicles and check-in records.
- **After-sales:** refunds and ticket changes.
- **Reference data:** route, station, city, and organization dimensions.

Key relationships: one passenger order can contain multiple tickets; a ticket belongs to one
schedule; a passenger may hold multiple orders and duplicate purchase attempts; one ticket can
have check-in attempts and at most one completed refund; a change links an original ticket to a
replacement ticket.

Detailed requirements and state transitions: [docs/business_requirements.md](docs/business_requirements.md).

## 7. Data Warehouse Architecture

The offline warehouse follows a layered architecture:

| Layer | Responsibility | Example naming |
| --- | --- | --- |
| ODS | Source-aligned ingestion, technical audit columns, minimal cleansing | `ods_freight_order_di` |
| DIM | Conformed dimensions, surrogate keys, SCD history | `dim_freight_customer` |
| DWD | Cleaned, standardized, explicitly grained detail facts | `dwd_freight_tracking_event` |
| DWS | Reusable period aggregates at defined dimensional grains | `dws_freight_daily` |
| ADS | Business-facing metrics and monitoring outputs | `ads_freight_overview` |

Partitioning, incremental loading, idempotency, SCD strategy, fact grains, and metric formulas
are defined in [docs/warehouse_design.md](docs/warehouse_design.md). The following fact tables
and aggregates are planned, not implemented:

- facts: `dwd_freight_order_detail`, `dwd_freight_waybill_detail`,
  `dwd_freight_tracking_event`, `dwd_passenger_ticket_detail`,
  `dwd_passenger_checkin_detail`;
- DWS: `dws_freight_daily`, `dws_freight_route_daily`, `dws_passenger_daily`,
  `dws_passenger_schedule_daily`;
- ADS: `ads_freight_overview`, `ads_passenger_overview`, `ads_route_operation`,
  `ads_transport_exception`, `ads_passenger_schedule_monitor`.

The real-time path is separate: domain events are published to Kafka and processed by Flink
using event time, watermarks, windows, keyed state, and checkpointing. Real-time metrics will be
reconciled with batch aggregates in a later batch.

## 8. AI-assisted Data Development

The planned AI layer is not a free-form SQL generator. It will be grounded in the governed
warehouse catalog and constrained by deterministic validation.

Planned modules:

1. **Metadata RAG:** retrieve table, column, metric, and relationship descriptions from a local
   knowledge index built from versioned metadata.
2. **Text-to-SQL:** generate candidate SQL from a user question and retrieved schema context.
3. **SQL review:** check dialect, table/column existence, joins, partition filters, and
   dangerous operations.
4. **SQL execution validation:** execute only read-only SQL against an isolated environment,
   enforce row/time limits, and return explainable errors.
5. **AI data-quality diagnosis:** combine failed quality checks, lineage, and aggregate evidence
   to produce hypotheses; the LLM does not own the ground-truth quality result.
6. **Automated business analysis:** generate narrative summaries over governed ADS metrics with
   citations to source metrics.

Guardrails: no credentials in prompts, no unrestricted DDL/DML, allow-listed schemas, prompt and
result audit logs, explicit fallback to human review, and evaluation datasets for SQL accuracy.

These modules are **Planned** for Batches 8 and 9. No AI implementation exists in Batch 0.

## 9. Project Structure

```text
logistics-data-intelligence-platform/
├── README.md
├── LICENSE
├── .gitignore
├── .env.example
├── pyproject.toml
├── docs/
│   ├── architecture.md
│   ├── business_requirements.md
│   ├── data_dictionary.md
│   ├── warehouse_design.md
│   ├── technical_decisions.md
│   └── development_plan.md
├── config/                  # Environment and runtime configuration (planned)
├── scripts/                 # Operational helper scripts (planned)
├── data/
│   ├── raw/                 # Local raw landing area; real data ignored
│   ├── processed/           # Generated intermediate data; ignored
│   └── samples/             # Small, labelled synthetic samples only
├── sql/                     # Source, ODS, DIM, DWD, DWS, ADS SQL (planned)
├── ingestion/               # Batch and streaming ingestion (planned)
├── warehouse/               # Spark, Hive, and shared warehouse models (planned)
├── streaming/               # Producers, Kafka assets, Flink jobs (planned)
├── quality/                 # Rules, checks, reports (planned)
├── orchestration/dags/      # Airflow DAGs (planned)
├── ai_assistant/            # AI SQL, RAG, review, diagnosis, analysis, evaluation (planned)
├── services/                # FastAPI and dashboard (planned)
├── tests/                   # unit, integration, e2e tests
└── docker/                  # Local platform environment (planned)
```

Directories without implementation are retained with a `.gitkeep` or a scoped `README.md`.
Empty Python modules are intentionally not created.

## 10. Development Roadmap

| Batch | Scope | Status |
| --- | --- | --- |
| 0 | Project initialization and design baseline | **Complete** |
| 1 | Business source database and reproducible synthetic data | Planned |
| 2 | Offline warehouse modeling | Planned |
| 3 | Spark offline ETL | Planned |
| 4 | Hive and HDFS integration | Planned |
| 5 | Kafka real-time ingestion | Planned |
| 6 | Flink real-time computation | Planned |
| 7 | Data-quality governance | Planned |
| 8 | AI SQL Assistant | Planned |
| 9 | AI data-quality diagnosis | Planned |
| 10 | Airflow orchestration | Planned |
| 11 | Data services and visualization | Planned |
| 12 | Integrated testing and delivery | Planned |

Each batch has explicit inputs, deliverables, tests, and acceptance criteria in
[docs/development_plan.md](docs/development_plan.md).

## 11. Quick Start

Batch 0 does not provide a runnable platform. The following commands verify the repository
foundation only.

### Prerequisites

- Python 3.11 or newer
- Git
- pytest and Ruff (the current environment may install them independently of the project)

### Verify the foundation

```bash
python -m venv .venv
# Windows Git Bash:
source .venv/Scripts/activate
# macOS/Linux:
# source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install "pytest>=8.0,<10.0" "ruff>=0.6,<1.0"

python -m pytest
python -m ruff check .
```

Copy `.env.example` to `.env` only when local connections exist. Do not commit `.env`.

There is intentionally **no** command to start Spark, Flink, Kafka, Airflow, MySQL, the API, or
the dashboard in Batch 0.

## 12. Testing

Foundation tests currently verify:

- required directories and placeholder files exist;
- all six design documents and README exist;
- documentation covers the five warehouse layers, both business domains, and batch/streaming
  chains;
- `.env.example` contains placeholders rather than real credentials;
- `.gitignore` excludes secrets, generated data, caches, and large binaries.

Run:

```bash
python -m pytest
python -m ruff check .
```

Future batches add unit, integration, and end-to-end tests. Integration and E2E tests must be
marked and must skip cleanly when local services are unavailable.

## 13. Performance Evaluation

Performance evaluation is **Planned**. This project will eventually report measurable results
for:

- batch ETL runtime, shuffle/IO volume, and partition pruning effects;
- incremental vs. full refresh cost and idempotent rerun behavior;
- streaming throughput, latency percentiles, watermark delay, and checkpoint duration;
- data-quality check runtime and anomaly detection precision/recall on labeled scenarios;
- Text-to-SQL execution accuracy and SQL-review rejection quality.

No benchmark result is claimed for Batch 0. Any future benchmark must state hardware, data
volume, software versions, configuration, workload, and measurement method. The project does not
claim PB-scale or production-scale experience.

## 14. Project Limitations

- Batch 0 is a documentation and scaffold baseline; no business functionality is implemented.
- Synthetic data will not reproduce every edge case of a real logistics enterprise.
- The intended local environment is small-scale and not representative of production SLAs.
- Source schemas will evolve in Batch 1, and this initial data dictionary will be refined.
- Spark, Flink, Kafka, Hive, Airflow, and provider-specific LLM compatibility are unverified.
- AI-generated SQL can be wrong; results require deterministic validation and human review.
- Security, privacy, multi-tenancy, compliance, and high availability are out of scope for the
  initial learning environment.
- Any metric definitions in the design documents are proposed baselines and require validation
  against Batch 1 semantics.

## License

[MIT](LICENSE)
