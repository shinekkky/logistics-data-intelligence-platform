# 技术选型与架构决策

> 文档状态：Batch 0 技术决策基线
>
> 重要说明：截至 Batch 0，只有 Python、pytest、Ruff 和 Git 参与了实际工程验证。
> MySQL、Spark、Hive、Parquet、Kafka、Flink、Airflow、FastAPI、LLM API 和 FAISS
> 均未安装、未连接、未运行。本文不提供“已验证兼容”的版本结论。

## 1. 选型原则

1. **服务业务目标**：技术只解决物流数据平台的明确问题，不以堆叠组件为目标。
2. **避免职责重复**：同一能力只保留一个主组件；例如离线计算统一使用 Spark SQL，
   不再引入第二套批计算框架。
3. **本地可复现**：优先支持单机/容器化实验，能通过配置和脚本重建。
4. **可分阶段验证**：每个技术只在对应 Batch 引入并测试，不在 Batch 0 预装完整环境。
5. **诚实记录状态**：明确“为什么选、负责什么、尚未验证什么”，不将计划当作结果。

## 2. 决策总览

| 领域 | 选择 | 主要职责 | 状态 |
| --- | --- | --- | --- |
| 编程语言 | Python >= 3.11 | 数据生成辅助、处理脚本、API、测试 | 部分用于 Batch 0 测试 |
| 源数据库 | MySQL | 货运/客运事务数据、关系约束、可回放源 | Planned — Batch 1 |
| 离线计算 | Apache Spark / Spark SQL | 离线 ETL、清洗、关联、聚合 | Planned — Batch 3 |
| 仓库元数据 | Apache Hive | 库表、分区、HDFS 外部表管理 | Planned — Batch 4 |
| 文件格式 | Apache Parquet | 数仓各层列式文件 | Planned — Batch 3–4 |
| 消息系统 | Apache Kafka | 业务事件发布、缓冲与回放 | Planned — Batch 5 |
| 流计算 | Apache Flink | 事件时间、水位、状态、实时指标 | Planned — Batch 6 |
| 调度 | Apache Airflow | 批处理 DAG、依赖、重试、回填 | Planned — Batch 10 |
| API | FastAPI | 只读指标与 AI 能力接口 | Planned — Batch 8/11 |
| 大模型 | 可配置 LLM API | 意图理解、候选 SQL、解释与总结 | Planned — Batch 8–9 |
| 检索 | FAISS | 本地 RAG 向量索引 | Planned — Batch 8 |
| 测试 | pytest | 单元、集成、E2E 测试 | Implemented — Batch 0 |
| 代码检查 | Ruff | Lint 与格式规则 | Implemented — Batch 0 |

## 3. 详细决策

### TD-01 Python >= 3.11

**决策**：项目要求 Python 3.11 或更高版本，使用 `pyproject.toml` 管理元数据和工具配置。

**原因**：

- Python 是模拟数据生成、辅助处理、AI 服务和测试的通用语言；
- 3.11+ 提供较好的性能和类型语法支持；
- 与未来 FastAPI、数据质量、LLM 工具链集成成本低；
- 本项目不是以 JVM 为主的多语言平台，保持一个主要脚本/服务语言更易维护。

**职责**：

- Batch 1：MySQL DDL 辅助、数据生成、数据校验；
- Batch 3：Spark 作业的 Python 入口与测试辅助（核心计算尽量使用 Spark SQL/DataFrame）；
- Batch 7：质量规则与检查执行；
- Batch 8–9：RAG、AI 服务；
- Batch 11：FastAPI 服务；
- 全部批次：pytest、Ruff、脚本。

**边界与待验证**：

- Spark/Flink/Airflow 对具体 Python 版本的兼容性尚不清楚；在搭建运行环境时锁定兼容版本。
- Batch 0 的实际验证环境是 Python 3.14.7，但这不构成对 Spark 等组件的兼容性证明。
- 不因追求新版本而破坏目标运行环境；必要时 CI/容器使用 3.11 或 3.12。

**未选择**：不引入 Poetry/Hatch 等额外构建体系作为硬依赖；先保持标准 `pyproject.toml`，
待出现打包需求再决策。Batch 0 不创建空 Python 包。

### TD-02 MySQL 作为业务源库

**决策**：使用 MySQL 存储货运和客运的事务型业务数据。

**原因**：

- 订单、运单、车票、支付等关系适合用关系模型和外键约束表达；
- 支持事务和一致的状态更新，能生成贴近业务系统的数据；
- 与离线数仓有清晰的边界和增量抽取语义；
- 本地部署和调试成本低。

**职责**：

- 落地 23 张源表（10 货运、11 客运含座位分配、2 源主数据）与 9 个仓库维度所需的数据基础；
- 维护主键、外键、组合唯一键、生成列唯一键、CHECK 约束与事务；
- 承载可控的重复、迟到、取消、退改签、座位冲突等练习场景；
- 作为 ODS 抽取的唯一业务源（至少在本项目模拟范围内）。

**边界**：

- 不将 MySQL 当作数仓查询引擎；
- 不让 ADS/API 直接跨库查询源表；
- 物理删除捕获未设计；Batch 1 优先使用状态字段，CDC 在 Batch 4/5 评估。
- CHECK 约束依赖 MySQL 8.0.16+ 的强制执行，需在 Batch 1 环境验证版本。

**版本**：具体 MySQL 版本待 Batch 1 环境验证后固定，不在本文件中宣称兼容。

### TD-03 Spark / Spark SQL 作为离线计算引擎

**决策**：离线 ETL、清洗、维度构建、事实构建和聚合使用 Apache Spark，核心 SQL 用 Spark SQL。

**原因**：

- 统一批处理/DataFrame/SQL 能力，适合 ODS→DIM→DWD→DWS→ADS；
- 与 Hive Metastore、Parquet、HDFS 集成成熟；
- 支持分区扫描、窗口去重、merge/覆盖等数仓常用模式；
- 能练习数据倾斜、分区裁剪、Shuffle、执行计划等岗位常见问题。

**职责**：

- 读取 ODS/Hive 外部表；
- 清洗、去重、维度查找、快照生成；
- 生成 DWD/DWS/ADS 表；
- 实现可重跑的任务入口（后续由 Airflow 调度）。

**边界**：

- 不用 Spark 实现流式秒级计算；实时链路由 Flink 负责；
- 不引入第二套离线计算引擎（例如同时用 Hive SQL 脚本和 Spark SQL 重复实现同一层）；
- Batch 0 不安装 Spark，也不创建 Spark 作业文件。

**版本**：Spark、Scala、Java、Python、Hive 的兼容组合在 Batch 3/4 锁定；当前未验证。

### TD-04 Hive 作为元数据/表管理层

**决策**：使用 Hive Metastore 管理数仓数据库、外部表、字段和分区元数据；数据文件为 HDFS 上的 Parquet。

**原因**：

- 让 Spark SQL 和后续查询共享统一表目录；
- 外部表不把数据生命周期强绑定到单个计算引擎；
- 分区元数据便于按 `dt` 裁剪和回溯；
- 是学习传统离线数仓/Hadoop 生态的合适组件。

**职责**：

- 管理 `logistics_ods`、`logistics_dim`、`logistics_dwd`、`logistics_dws`、
  `logistics_ads` 等数据库；
- 定义表、分区、注释和存储位置；
- 与 Spark SQL 协作读写 Parquet。

**边界**：

- Hive 不作为额外计算引擎重复承担 Spark 的转换职责；
- 不在 Hive 中存明细数据的第二份副本；
- 表定义由版本化 SQL 管理，避免手工漂移。

**未验证**：Hive Metastore 与 Spark 的具体版本组合、Windows 本地兼容性和 HDFS 配置均未验证。

### TD-05 Parquet 作为列式存储格式

**决策**：ODS/DIM/DWD/DWS/ADS 的主要持久化格式使用 Parquet。

**原因**：

- 列裁剪和压缩适合分析型扫描；
- 与 Spark、Hive、HDFS 生态兼容；
- 保留 schema，支持嵌套类型扩展；
- 相比 CSV 减少解析成本和体积。

**职责**：

- 承载各层实际数据文件；
- 与 Hive 分区目录结合支持 `dt` 裁剪；
- 为后续 Benchmark 提供可测量的文件格式基础。

**边界**：

- 不将 Parquet 用作 Kafka 消息格式（初始实时消息格式另行决策）；
- 小文件和压缩参数需在 Batch 4 根据实际规模调优；
- Batch 0 不生成任何 Parquet 文件。

### TD-06 Kafka 作为实时消息总线

**决策**：使用 Kafka 承载货运/客运业务事件。

**原因**：

- 解耦业务事件生产与 Flink 消费；
- 支持按业务键分区、消息回放和消费位点管理；
- 适合练习实时接入、重复事件、乱序和延迟场景；
- 是物流跟踪、订单和检票事件的常见实时入口。

**职责**：

- 承载 `freight.*` 与 `passenger.*` 事件；
- 按业务键（运单、车票、班次）分区保持局部分序；
- 保存可回放的事件日志，供重现与对账；
- 作为 Flink source。

**边界**：

- 不作为长期数据仓库；Kafka 的保留期受配置限制，最终事实仍进入离线/实时存储；
- 不重复担任任务调度、元数据管理或数据质量存储；
- 初始消息格式倾向 JSON 以方便学习，是否换 Avro/Protobuf 在 Batch 5 通过 schema 演进和
  体积评估决定，不在 Batch 0 锁定。

**未验证**：Kafka 部署模式、分区数、保留策略和 Python 生产客户端版本均待验证。

### TD-07 Flink 作为流计算引擎

**决策**：使用 Apache Flink 处理实时事件，依赖 event time、watermark、window、state 和 checkpoint。

**原因**：

- 提供原生事件时间语义，适合轨迹迟到和乱序；
- 支持有状态聚合和容错；
- 与 Kafka 集成成熟；
- 可以明确展示实时数仓的关键工程问题。

**职责**：

- 消费 Kafka 事件；
- 以事件时间窗口计算实时指标；
- 维护运单/车票/班次状态；
- 通过 checkpoint 支持故障恢复；
- 将结果写入计划中的实时结果存储。

**边界**：

- 不承担离线 T+1 全量重算；
- 不宣称端到端 exactly-once，除非 Batch 6 故障注入测试证明；
- 状态 TTL、允许迟到、窗口类型和 sink 语义均待实现与测试。

### TD-08 Airflow 作为任务编排

**决策**：使用 Apache Airflow 编排批量数据链路。

**原因**：

- 显式 DAG 依赖，适合 ODS→DIM→DWD→DWS→ADS；
- 支持重试、回填、SLAs 和运行审计；
- Python DAG 便于参数化业务日期与批次；
- 与 Spark、数据质量任务集成相对直接。

**职责**：

- 调度数据抽取、Spark 作业、质量检查、ADS 刷新；
- 管理任务失败与重试；
- 记录每次运行状态、日志和运行参数；
- 在需要时回填指定日期范围。

**边界**：

- Airflow 不负责实际计算，只做编排；
- 不用 Airflow 替代事件流或实时调度；
- 不在 Batch 0 安装 Airflow，也不提前编写 DAG。

### TD-09 FastAPI 作为数据服务框架

**决策**：使用 FastAPI 提供只读经营指标和 AI 助手接口。

**原因**：

- 轻量，类型友好，自动生成 OpenAPI 文档；
- 容易进行请求/响应契约测试；
- 与 Python AI 工具链协作自然；
- 对本地演示和后续 dashboard 足够。

**职责**：

- 暴露 ADS 指标查询接口；
- 为 AI SQL assistant 提供受控入口；
- 统一响应结构、错误处理和访问日志；
- 通过只读数据库/查询层访问数仓。

**边界**：

- 不承担批处理与 OLAP 引擎职责；
- 不向客户端开放任意 SQL 或写入能力；
- Batch 0 不实现 API 代码或依赖。

### TD-10 可配置 LLM API

**决策**：通过抽象客户端调用可配置的 LLM API，不将业务代码绑定到某个单一供应商；
具体提供商、模型和参数在 Batch 8 的环境验证后锁定。

**原因**：

- 自然语言理解、SQL 生成和解释需要 LLM；
- 抽象接口便于比较供应商、控制成本和替换模型；
- 避免 API Key、模型名和定价散落在业务代码；
- 便于离线测试用 mock 替代真实模型。

**职责**：

- Text-to-SQL 生成候选 SQL；
- SQL Review 提供辅助解释（最终判定仍由确定性规则）；
- 质量诊断生成原因假设和排查建议；
- 经营分析生成基于指标数据的摘要。

**边界与待验证**：

- 不直接执行 LLM 生成 SQL；
- 不向 LLM 发送凭据和明文敏感数据；
- Prompt 版本、上下文限制、成本、可用性、SQL 准确率未知，必须评估；
- 具体模型/供应商版本不在 Batch 0 宣称兼容或可用。

### TD-11 FAISS 作为首期向量索引

**决策**：RAG 首期使用 FAISS 本地索引，不同时引入 Chroma。

**原因**：

- FAISS 是成熟向量检索库，本地运行，无额外服务；
- 适合个人项目的小规模元数据索引；
- 可以直接控制索引构建、持久化和相似度评估；
- 与只读的元数据检索边界一致。

**职责**：

- 索引表、字段、指标定义、业务规则和设计文档；
- 根据问题检索相关元数据和文档片段；
- 为 Text-to-SQL 和诊断提供上下文。

**边界**：

- 元数据版本与索引版本必须绑定；
- 索引文件不提交到 Git（已在 `.gitignore` 排除）；
- FAISS 不负责生成 embedding，embedding 模型在 Batch 8 选定并记录；
- 如果后续需要多用户持久化和内置过滤，再评估 Chroma 等方案，但不当前同时引入。

### TD-12 pytest 作为测试框架

**决策**：使用 pytest，配置 `tests/` 为测试根，支持 unit/integration/e2e 三层。

**原因**：

- fixture 和参数化适合数据与文档验证；
- 插件生态成熟；
- 可在 Batch 0 实际运行，验证项目结构与配置；
- 后续可扩展 Spark/LocalStack/服务集成测试。

**职责**：

- Batch 0：目录、文档、密钥、忽略规则检查；
- 后续：契约、状态机、数据质量、幂等、集成和 E2E 测试；
- 集成/E2E 测试要标记并可在缺少服务时跳过。

### TD-13 Ruff 作为代码质量工具

**决策**：使用 Ruff 做 lint 检查，统一行宽、导入排序、规则集和格式。

**原因**：

- 单一快速工具，减少 flake8/isort/black 多工具组合；
- 规则可版本化配置；
- 适合 CI 和本地预检。

**职责**：

- 检查 Python 代码语法、导入、常见错误和现代化建议；
- 与 pytest 一起作为基础工程门禁。

**边界**：不替代类型检查、数据契约测试或人工审查；项目暂不引入 mypy，避免空配置和多余依赖。

## 4. 组件职责分工与反重复

```text
事务写入/约束:   MySQL
离线计算:        Spark SQL
表元数据:        Hive Metastore
列式文件:        Parquet
共享文件系统:    HDFS
实时消息:        Kafka
实时计算:        Flink
批任务编排:      Airflow
应用接口:        FastAPI
知识检索:        FAISS
生成式能力:      LLM API（可配置）
测试/工作流验证: pytest + Ruff
```

明确不引入的重复角色：

- 不再引入另一套批计算引擎来复制 Spark 作业；
- 不同时使用 FAISS 和 Chroma；
- 不将 Hive SQL 脚本作为与 Spark 平行、长期漂移的第二套 ETL；
- 不引入独立的向量数据库服务和本地 FAISS 同时服务同一索引；
- 不提前引入 Kafka Streams 或 Spark Structured Streaming 作为第三套实时实现。

## 5. 版本与兼容性策略

版本兼容性将在各 Batch 的环境验证中确定，**当前没有任何已验证的跨组件兼容矩阵**。

| 组件组 | 待锁定内容 | 计划验证点 |
| --- | --- | --- |
| Python + pytest/Ruff | 运行时 Python 版本、工具版本 | Batch 0 已有本地工具验证；CI 后续补充 |
| MySQL | MySQL 版本、字符集、时区、驱动 | Batch 1 |
| Spark/Hive/HDFS/Java/Python | 版本组合、Metastore、Kerberos 不涉及 | Batch 3–4 |
| Kafka/Flink | broker/客户端/作业版本、checkpoint 后端 | Batch 5–6 |
| Airflow | Python 版本、executor、provider 版本 | Batch 10 |
| FastAPI + 查询驱动 | 框架与驱动版本、连接池 | Batch 11 |
| LLM + embedding + FAISS | 提供商、模型、上下文限制、embedding 维度 | Batch 8–9 |

版本锁定原则：

1. 记录在配置文件或 lock 文件中，不在 README 中凭记忆写版本；
2. 兼容性以实际启动、集成测试和最小工作负载为准；
3. 变更关键版本时更新本节和开发计划；
4. Batch 0 的 `pyproject.toml` 只设置项目要求和 pytest/Ruff 的开发依赖范围，不安装数据平台运行时。

## 6. 安全与运维约束

- 所有敏感配置使用环境变量；`.env` 被忽略，`.env.example` 只放占位符。
- LLM API Key 不写入 Prompt、不进入 Git、不打印到日志。
- 源库/数仓连接使用最小权限；ADS 服务只读。
- 本地 Docker/服务端口不默认暴露到公网。
- 不提交真实业务数据或大文件；样例只允许明确标记的小型合成数据。
- 所有关键技术决策的变更需在本文追加记录，而不是只改实现。

## 7. 开放决策

以下决策明确延后，不在 Batch 0 臆定：

1. 数据生成是否使用纯 Python 标准库还是引入 Faker 等依赖（Batch 1）。
2. Kafka 消息 schema 采用 JSON、Avro 还是 Protobuf（Batch 5）。
3. Flink sink 与精确一次语义的具体存储和配置（Batch 6）。
4. 质量规则引擎使用自研 Python 规则、SQL 规则还是现有框架（Batch 7）。
5. LLM/embedding 的具体供应商、模型、限流与成本预算（Batch 8）。
6. 向量索引的切分、更新与版本管理方式（Batch 8）。
7. API 的数仓查询后端和连接池（Batch 11）。
8. 本地编排是否全部容器化及资源限制（各环境 Batch + Batch 12）。

## 8. Batch 0.1 模型修订决策（2026-12）

### TD-14 源主数据与数仓维度分离

**决策**：源库自治维护 `source_city` 与 `source_organization`；业务表外键只指向源实体；
数仓维度（`dim_city`、`dim_organization` 等）由 ETL 从源主数据独立构建。

**原因**：操作型系统不得依赖分析型系统；源 ID 与仓库代理键是两套标识，混用会破坏
源库可移植性与数仓 SCD 能力。ODS 保留源 ID 用于追溯，DWD 及以上只保存代理键。

### TD-15 客户维度分域

**决策**：拆分原 `dim_customer` 为 `dim_freight_customer`（货主主体，企业/个人）与
`dim_passenger`（自然人乘客，仅脱敏属性）；不建共享客户维表。

**原因**：两类主体的业务键、属性、隐私约束和分析口径不同；强行合并会造成粒度歧义和
脱敏规则冲突。共享主体（party）维度留待出现真实跨域需求时再评估。

### TD-16 座位分配采用独立分配表 + 生成列唯一键

**决策**：新增 `passenger_seat_allocation`；唯一性由生成列 `active_seat_key`
（仅 `ACTIVE` 行生成"班次:座位"键）+ 唯一索引强制；分配与车票创建在同一事务提交。

**备选方案对比**：
1. 独立分配表 + 生成列唯一键（**选定**）：可表达占用生命周期（`allocated_at`/`released_at`）、
   保留历史、数据库强制、与车票状态解耦；
2. 车票表内生成列条件唯一：实现简单，但活跃状态集合跨越多个票状态（ISSUED/CHECKED_IN/...），
   条件表达式脆弱，且缺少占用/释放时间与独立审计。

**原因**：MySQL 8 没有部分唯一索引；生成列 + 唯一索引是数据库原生、可验证的条件唯一机制。

### TD-17 MySQL 8 约束执行分层

**决策**：能用数据库表达的不变量（组合唯一、生成列唯一、CHECK、外键）由 MySQL 8 强制；
状态机迁移、组织无环、时间不重叠等由应用事务 + 数据质量检查兜底。
每条不变量的执行主体在数据字典 7.2 矩阵中登记。

**原因**：MySQL 8.0.16+ 强制 CHECK；生成列唯一索引提供条件唯一能力；
把所有规则压给应用或质量检查会留下并发缺口。

### TD-18 现金口径与收入命名

**决策**：源库流水 `amount` 恒为正数，方向由类型（`PAYMENT/REFUND/ADJUSTMENT/REVERSAL`）
表达；净现金在数仓计算；指标一律使用现金/业务量命名（`net_cash_amount` 等），
禁止将净现金流入命名为 `revenue`；每个金额指标必须声明计算基准日期。

**原因**：避免把简单现金流动误标为会计收入；保证跨层口径一致、可对账。

### TD-19 SCD2 半开区间与当前版本约定

**决策**：维度有效性区间为 `[effective_from, effective_to)`；当前版本 `effective_to`
统一为 `NULL`；相邻版本不重叠、不间断；迟到变更按业务生效时间插入版本并登记回溯清单。

**原因**：半开区间语义清晰、可做 as-of join；NULL 哨兵二选一后全项目统一，
消除 Batch 0 遗留的开放问题。

## 9. 变更记录

| 日期 | 变更 | 状态 |
| --- | --- | --- |
| 2026-12-05 | 建立 Batch 0 技术选型基线 | Proposed |
| 2026-12-05 | Batch 0.1：源主数据分离、客户维度分域、座位分配方案、MySQL 8 约束分层、现金口径命名、SCD2 半开区间 | Proposed |
