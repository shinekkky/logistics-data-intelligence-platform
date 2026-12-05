# 离线数据仓库设计

> 文档状态：Batch 0 设计基线，未实现
>
> 目标环境：Spark SQL + Hive Metastore + HDFS + Parquet
>
> 重要说明：本文中的库、表、分区、指标和加载策略均为计划设计。Batch 0 没有创建任何
> Hive 表、Spark 作业或实际数据。具体字段以 Batch 1 源库落地和 Batch 2 建模评审结果为准。

## 1. 设计目标与原则

1. **明确粒度**：每张事实表只承载一种粒度，必须能回答“一行代表什么”。
2. **分层清晰**：ODS 保源、DIM 统一、DWD 明细、DWS 汇总、ADS 应用；禁止跨层反向依赖。
3. **可重跑**：同一业务日期、同一批次重复执行，结果应保持一致且不重复。
4. **可追溯**：每层保留批次、来源、入库时间；金额与状态可回溯到源记录。
5. **一致性维度**：跨货运/客运共享日期、城市、站点、线路、车辆、客户、组织、司机维度。
6. **指标唯一口径**：同名指标只能有一个定义；取消、退款、重复、迟到数据的处理必须明确。
7. **分区可裁剪**：按业务日期分区；查询必须带分区条件。
8. **增量优先但不牺牲正确性**：优先增量/分区覆盖；出现迟到或回撤时允许重算受影响日期。
9. **批流共用语义**：实时层可以有自己的物理表，但业务键、状态和指标定义与本设计兼容。

## 2. 分层架构

### 2.1 总览

```text
MySQL 源库
   │
   ▼
ODS  (source-aligned; Hive external Parquet; dt partitions)
   │
   ├──► DIM (conformed dimensions; SCD1/SCD2; surrogate keys)
   │
   ▼
DWD  (cleaned detail facts and immutable events)
   │
   ▼
DWS  (reusable daily aggregates)
   │
   ▼
ADS  (application-facing metrics and monitoring)
```

### 2.2 各层职责

| 层 | 职责 | 允许的转换 | 不负责 |
| --- | --- | --- | --- |
| ODS | 保留源结构与增量版本，审计可追溯 | 类型标准化、技术字段、最小清洗 | 复杂业务关联、指标计算 |
| DIM | 统一实体、代理键、属性历史 | 去重、标准化、SCD、映射 | 事实度量聚合 |
| DWD | 清洗、校验、维度关联、明确粒度事实 | 状态解析、事件去重、快照生成、度量派生 | 面向单一页面的定制指标 |
| DWS | 复用型周期聚合 | 按日期/维度汇总、比率计算 | 直接对接前端布局 |
| ADS | 业务应用指标、监控结果 | 最终展示口径、阈值、排行 | 回写业务库或替代 DWD |

### 2.3 ODS 层

**目标**：忠实承接 MySQL 表，不在此层“修正”业务结论。

- 表命名：`ods_<domain>_<entity>_<load_type>`。
  - `di`：按日增量（mutable/append 数据）；
  - `df`：按日全量快照（小体量参考数据）。
- 来源：Batch 1 的 `logistics_source` 各表；由批接入程序抽取到 Hive 外部表。
- 主要字段：
  - 源表全部字段（类型按 Hive 映射，例如 `BIGINT`、`STRING`、`DECIMAL(18,2)`、`TIMESTAMP`）；
  - `etl_batch_id STRING`：一次装载的唯一批次；
  - `source_system STRING`：如 `mysql_logistics`；
  - `source_table STRING`：源表全名；
  - `source_updated_at TIMESTAMP`：源记录更新时间（如适用）；
  - `ingest_time TIMESTAMP`：进入 ODS 的时间；
  - `record_hash STRING`：业务字段规范化后的哈希，用于变更检测；
  - 分区列 `dt STRING`（`yyyy-MM-dd`）。
- 不在此层做跨表关联、业务状态修正、金额重算或指标聚合。
- 物理删除：若源表有物理删除且没有 CDC，仅靠每日增量无法可靠推断；本设计优先通过
  `status`/软删除表达状态，物理删除的捕获方案在 Batch 5 的 CDC 设计中单独评估。

**加载策略**

| 源表类型 | 示例 | ODS 策略 |
| --- | --- | --- |
| 源主数据 | `source_city`、`source_organization` | 每日全量 `df`，按自然键去重 |
| 低频参考数据 | 客户、乘客、站点、线路、车辆、司机 | 每日全量 `df`，按自然键去重 |
| 可变业务实体 | 订单、运单、车票、班次 | 按 `updated_at` 增量 `di`，保留每日版本 |
| 追加事件 | 轨迹、检票、支付流水 | 按事件时间/主键增量 `di`，只追加，不覆盖历史 |
| 支付/退款尝试 | 支付、退款、改签 | 按更新水位增量，保留状态变化版本 |

### 2.4 DIM 层

**目标**：为事实表提供稳定、可复用、有历史的一致维度。

- 表：`dim_date`、`dim_city`、`dim_station`、`dim_route`、`dim_vehicle`、
  `dim_freight_customer`、`dim_passenger`、`dim_organization`、`dim_driver`。
- 代理键：`<entity>_key BIGINT`，由仓库稳定生成；事实表只保存代理键，不直接用源 ID 连接。
- 业务键：
  - `dim_city.city_code`；
  - `dim_station (source_domain, station_code)`；
  - `dim_route (source_domain, route_code)`；
  - `dim_vehicle (source_domain, vehicle_code)`；
  - `dim_freight_customer.customer_code`；
  - `dim_passenger.passenger_no`；
  - `dim_organization.org_code`；
  - `dim_driver.driver_no`。

**源主数据 → ODS → DIM 映射**（Batch 2 落地为 ODS 外部表后构建）：

| 源实体 | ODS 计划表 | 仓库维度 |
| --- | --- | --- |
| `source_city` | `ods_source_city_df` | `dim_city` |
| `source_organization` | `ods_source_organization_df` | `dim_organization` |
| `freight_customer` | `ods_freight_customer_df` | `dim_freight_customer` |
| `passenger_info` | `ods_passenger_info_df` | `dim_passenger` |

> **键语义**：源 ID 是操作型标识；`*_key` 是仓库代理键（分析型标识）。两者取值不同，
> 不得假设相等；ODS 保留源 ID 用于追溯，DWD 及以上只保存代理键。
> 维度表由仓库 ETL 独立维护，源库不感知、不引用任何 `dim_*` 对象。

**客户维度分域决策**：货运客户（企业/个人货主）与乘客（自然人）是不同实体，
分别使用 `dim_freight_customer` 与 `dim_passenger`，不建共享客户维表；
共享主体（party）维度仅在出现明确跨域业务需求时再评估。
- 分区：维度表体量小，设计为**不按日期分区**的完整历史表，以单个已压缩数据集维护；
  不采用每日全量快照堆积，避免无意义的存储和版本重复。`dim_date` 为预生成静态表。
- 维度表全量重算后发布；或对 SCD2 使用受控 merge。两种方式都必须保证当前版本唯一。
- 事实与维度连接原则：
  - 事件/交易事实使用事件发生时刻有效的维度版本；
  - 日快照事实使用快照日结束时刻有效的维度版本；
  - 分析当前视角可显式使用 `is_current = 1`；
  - 禁止用最新维度属性覆盖历史事实所需的历史版本。

### 2.5 DWD 层

**目标**：提供已经清洗、标准化、与维度关联的明细事实。

- 表命名：`dwd_<domain>_<subject>_detail` 或 `dwd_<domain>_<subject>_event`。
- 主要工作：
  - 按业务键/事件 ID 去重；
  - 枚举标准化与非法值隔离；
  - 时间字段解析、时区和业务日期归属；
  - 金额/重量/体积精度统一；
  - 维度代理键查找；
  - 派生基础标记（是否取消、是否迟到、是否成功检票等）；
  - 快照事实按日生成，事件事实按事件日期分区。
- 异常记录不静默丢弃：进入隔离表或质量明细，保留源键和失败原因。
- 禁止在 DWD 层生成跨日累计、排名、展示用同环比等应用指标。

### 2.6 DWS 层

**目标**：沉淀可复用、可对账的周期聚合。

- 表命名：`dws_<domain>_<subject>_<period>`。
- 主要粒度：`stat_date` 或 `stat_date + 业务维度键`；每张表的粒度在本文第 8 节明确。
- 指标值优先保存**可加基础度量**（计数、金额、重量、时长总量），比率在 DWS/ADS 或查询时
  按明确分子/分母计算；为保证一致性，也可以保存已定义的比率及其分子/分母。
- 分区：`dt STRING`，一天一个分区；迟到数据可回溯重算该分区。
- 不允许 DWS 读取 MySQL；只读取 DWD、DIM 和受控的映射表。

### 2.7 ADS 层

**目标**：服务 API、看板和 AI 分析，输出已治理的应用指标。

- 表命名：`ads_<subject>_<purpose>`。
- 每张 ADS 表必须声明指标口径、时间范围、刷新频率和负责来源。
- 它可以包含每日快照、告警标记、排名和比率，但不得成为新的口径源头。
- 默认只读；API 不执行跨 ADS 的任意大范围即席查询。
- 分区：`dt STRING`；历史分区保留稳定结果，除非上游修正触发显式重算。

## 3. 命名规范

### 3.1 数据库与表

| 对象 | 规范 | 示例 |
| --- | --- | --- |
| Hive 数据库 | `logistics_<layer>` | `logistics_ods`, `logistics_dwd` |
| ODS 表 | `ods_<domain>_<entity>_<di|df>` | `ods_freight_order_di` |
| DIM 表 | `dim_<entity>` | `dim_freight_customer` |
| DWD 表 | `dwd_<domain>_<subject>_<detail|event>` | `dwd_freight_tracking_event` |
| DWS 表 | `dws_<domain>_<subject>_<period>` | `dws_freight_daily` |
| ADS 表 | `ads_<subject>_<purpose>` | `ads_transport_exception` |
| 临时表/视图 | `tmp_<layer>_<table>_<batch>` / `v_<purpose>` | `tmp_dwd_waybill_20260101` |
| 质量结果表 | `dq_<subject>_result`（计划） | `dq_freight_result` |

- 库名前缀可以按环境加 `dev_` / `test_`，表名本身不加环境后缀。
- 所有表和字段必须有中文或英文注释；注释与数据字典同名同义。
- 不创建含义不明的缩写；`cnt`、`amount`、`rate`、`minutes` 等指标后缀须固定使用。

### 3.2 字段命名

| 类型 | 规范 | 示例 |
| --- | --- | --- |
| 主键/代理键 | `*_id` 为源主键，`*_key` 为维度代理键 | `waybill_id`, `freight_customer_key` |
| 业务键 | `*_no` 或 `*_code` | `order_no`, `route_code` |
| 金额 | `*_amount` | `paid_amount` |
| 计数 | `*_cnt` | `order_cnt` |
| 比率 | `*_rate` | `on_time_rate` |
| 时长 | `*_minutes` | `transit_minutes` |
| 标记 | `is_*` | `is_late_sign` |
| 时间 | `*_time` / `*_date` / `*_ts` | `paid_at` (源字段), `stat_date` |
| 技术字段 | `etl_*`, `ingest_*` | `etl_batch_id` |

## 4. 分区规划

| 层 | 分区键 | 取值与语义 | 说明 |
| --- | --- | --- | --- |
| ODS | `dt` | 抽取业务日期 `yyyy-MM-dd` | 每个抽取批次落在对应日期；全量参考表也按抽取日保留 |
| DIM | 无业务日期分区 | 完整小型历史表 | 控制文件数量；SCD 以版本字段表达 |
| DWD 事件事实 | `dt` | 事件发生业务日期 | 轨迹、检票、支付等按事件日期 |
| DWD 快照事实 | `dt` | 快照业务日期 | 运单、订单、车票按日累计快照 |
| DWS | `dt` | 汇总统计日（等于 `stat_date`） | 重算某日只需覆盖该分区 |
| ADS | `dt` | 指标统计日 | 看板按日期区间扫描 |
| 质量结果 | `dt` + 规则维度（计划） | 检查日期 | 可按表/规则裁剪 |

约束：

- 分区字段为 `STRING`，统一 `yyyy-MM-dd`，不从字符串直接做业务算术，先转换日期类型。
- 查询必须带 `dt` 范围；禁止全表扫描。
- 不使用“年/月/日”多级分区，避免本地小数据产生过多小文件；后续数据量增大再评估复合分区。
- 小文件治理：按日/批次控制输出文件数；临时小文件先合并再发布。

## 5. 主键、业务键与去重

### 5.1 键的层次

1. **源主键**：如 `order_id`、`tracking_id`、`ticket_id`，用于追溯源记录。
2. **业务唯一键**：如 `order_no`、`event_id`、`checkin_no`，用于跨系统/幂等识别。
3. **维度代理键**：如 `freight_customer_key`、`passenger_key`，用于事实关联和 SCD 历史。
4. **事实唯一键**：由粒度决定，如 `(dt, waybill_id)` 或 `(dt, ticket_id)`。

### 5.2 主要唯一性约定

| 表 | 事实唯一性 |
| --- | --- |
| `dwd_freight_order_detail` | `(dt, order_detail_id)` |
| `dwd_freight_waybill_detail` | `(dt, waybill_id)` |
| `dwd_freight_tracking_event` | `event_id`（全局）；分区内 `dt + tracking_id` 辅助校验 |
| `dwd_passenger_ticket_detail` | `(dt, ticket_id)` |
| `dwd_passenger_checkin_detail` | `checkin_id`；业务幂等键 `checkin_no` |
| `dws_freight_daily` | `(dt, stat_date)`（单一行/日） |
| `dws_freight_route_daily` | `(dt, stat_date, route_key)` |
| `dws_passenger_daily` | `(dt, stat_date)` |
| `dws_passenger_schedule_daily` | `(dt, stat_date, schedule_id)` |

源表/ODS 的唯一性不等于 DWD 的唯一性：DWD 必须按目标粒度重新去重，不能假设上游已绝对干净。

### 5.3 去重策略

- 追加事件以事件幂等 ID 去重：重复事件保留最早/最新一条需按业务定义锁定，默认保留
  `ingest_time` 最新且业务内容一致的记录；内容冲突进入质量隔离。
- 可变源记录取 `updated_at DESC, ingest_time DESC, source_pk DESC` 的第一条作为最新版本。
- 订单快照中，同一 `order_detail_id` 只保留一个 `dt` 版本。
- 去重必须确定性排序，不能依赖 Spark 非确定性文件顺序。

## 6. 增量加载、幂等与回溯

### 6.1 各层增量策略

| 层 | 策略 | 批次边界 | 说明 |
| --- | --- | --- | --- |
| ODS | 按 `updated_at` 水位/事件时间抽取；参考表全量 | `dt` + 水位 | 先写临时分区，校验通过后发布 |
| DIM | 全量属性比较生成 SCD 版本；发布当前历史全集 | 每次构建 | 小型维度重建比复杂增量更可控 |
| DWD 事件 | 按事件业务日期增量追加/覆盖受影响分区 | 事件日期 | 迟到事件回写对应 `dt` 分区 |
| DWD 快照 | 按快照日从 ODS 当前可见版本重建 | 快照日 | 只覆盖目标 `dt` 分区 |
| DWS | 从 DWD 重算目标统计日 | 统计日 | 分区覆盖，不跨日追加 |
| ADS | 从 DWS 重算目标展示日 | 展示日 | 分区覆盖，可重跑 |

### 6.2 幂等原则

1. **先写临时位置，再原子发布**：如 `INSERT OVERWRITE` 目标分区，或写 staging 后校验再替换。
2. **以幂等键去重**：事件 ID、业务编号、快照 `dt + 主键`。
3. **批次可重复**：同一 `dt`/数据区间任务重试必须产生相同结果；计数和金额不能翻倍。
4. **失败不发布**：任务失败或质量门禁未通过时，目标分区保持上一次成功版本。
5. **批次账本**：记录 `batch_id`、上下游分区、开始/结束时间、行数、状态、质量结果。
6. **不要用 `INSERT INTO` 反复追加**到无去重保障的事实表。

### 6.3 迟到数据与回溯

- 事件事实按 `event_time` 归属业务日期；超过水位的事件回写历史分区，并触发下游对应日期重算。
- 日快照事实：若源记录在后续日期才到达，保持原快照事实不变，同时生成新的快照版本；
  若需要修正历史快照，必须通过显式的“回溯重算”任务，不得悄悄覆盖。
- DWS/ADS 的重算范围由受影响业务日期集合决定；回填必须记录原因、发起人、影响分区和对比结果。
- 允许实时层先输出近似结果，但离线修正后以离线为准。

## 7. SCD 策略

### 7.1 Type 1 与 Type 2 的选择

| 场景 | 策略 | 理由 |
| --- | --- | --- |
| 录入错别字、明显的字符编码修正 | Type 1 覆盖 | 修正错误，不应产生错误历史 |
| 客户联系电话/脱敏展示值修正 | Type 1（非分析历史属性） | 不作为历史归属依据 |
| 城市等级/大区调整 | Type 2 | 历史分析需保留当时归属 |
| 线路里程/计划时长调整 | Type 2 | 历史运输计划应按当时线路属性解释 |
| 车辆车型、载重、座位数变更 | Type 2 | 影响时效/容量分析 |
| 组织层级、运营归属调整 | Type 2 | 历史责任归属需保留 |
| 客户信用等级调整 | Type 2 | 风控历史有意义 |
| 司机准驾车型、任职状态变化 | Type 2 | 安全与调度历史有意义 |
| 站点启用/关闭 | Type 2 | 历史班次应归到当时状态 |

SCD3 不采用；当前状态查询通过 `is_current = 1` 或版本区间完成。

### 7.2 SCD2 字段与加载规则

统一字段：

- `effective_from DATETIME`：版本生效时间，来源于可审计的业务更新时间；
- `effective_to DATETIME`：版本失效时间，**统一使用 `NULL` 表示当前版本**（本项目决策，
  不使用哨兵值）；有效性区间为半开区间 `[effective_from, effective_to)`；
- `is_current TINYINT(1)`：当前版本标记；
- `version_number INT`：同一自然键的递增版本号；
- `created_at / updated_at`：ETL 写入/更新审计时间，与业务有效性区间相互独立。

**有效性区间规则**：

- 有效性区间为半开区间 `[effective_from, effective_to)`：`effective_to` 等于下一版本的
  `effective_from`；
- 相邻版本不得重叠，也不得存在间断；
- `effective_from` 必须早于 `effective_to`；
- 每个自然键至多一个 `is_current = 1` 的版本，且该版本 `effective_to` 为 `NULL`；
- 维度查询按“事件时刻/快照日落在哪个版本区间”选择版本，即 as-of join。

加载步骤：

1. 读取源/ODS 最新记录，按自然键取最新版本。
2. 计算业务属性哈希（不含技术字段和有明确 Type 1 规则的字段）。
3. 与当前版本比较：
   - 无变化：不新增版本；
   - Type 1 字段变化：原地更新当前版本；
   - Type 2 字段变化：关闭旧版本（`effective_to`、`is_current=0`），插入新版本。
4. 使用确定性顺序和唯一约束保证同一自然键只有一个当前版本。
5. 迟到的维度变更：按业务生效时间插入历史版本或修正边界；必须重新评估受影响事实的维度和指标。

**迟到变更纠正策略**：

1. 按业务生效时间插入新版本，并修正相邻版本的 `effective_to` / `is_current` 边界；
2. 若历史区间被改写，生成受影响（自然键 × 日期区间）清单，列入事实分区回溯重算计划；
3. 重算前不得静默覆盖任何历史版本；边界冲突（重叠、间断）进入质量隔离；
4. 纠正操作记录原因、发起人与影响范围，保证可审计。

事实表保存代理键，所以 SCD 变化不会原地改写历史事实。查询“当前维度属性”时显式使用当前版本，
查询“事件时属性”时使用事实中已固化的代理键。

### 7.3 SCD 与幂等

- 业务属性哈希相同则不得重复新增版本。
- 重跑维度加载时，先基于同一输入重建版本集，目标表使用受控覆盖/merge，结果不因重跑而变化。
- `effective_from` 相同且业务键相同的多版本视为冲突，必须进入质量隔离。

### 7.4 拉链维度（SCD2）适用场景

本项目的拉链维度使用 `effective_from` / `effective_to` / `is_current` / `version_number`
表达同一自然键的连续版本。适用判断如下：

**适合使用拉链维度：**

- 属性变化后，历史事实必须按“事件发生时”的属性解释，例如线路里程、车辆座位数、组织归属；
- 需要用某个截止日期还原维度状态（as-of join）；
- 变化频率可控，且每次变化有可靠业务生效时间；
- 历史归属错误会改变经营分析结论的场景。

**不适合使用拉链维度：**

- 纯录入错误修正，应使用 Type 1 覆盖，避免把错误数据当成历史；
- 日历维度等静态数据，使用 Type 0；
- 只用于展示、不参与历史分析的联系方式等属性，可按 Type 1 处理；
- 每次装载都无法确定业务生效时间的高频变更；应先治理时间戳，而不是制造大量不可信版本。

**拉链维度成本：**

- 行数增加，查询当前视图必须过滤 `is_current = 1`；
- 事实关联必须选择快照日或事件时刻对应的版本；
- 迟到维度变更可能要求回溯历史分区或补充映射，需记录影响范围；
- 当前版本的 `effective_to` 统一为 `NULL`（已决策，不再开放）。

### 7.5 维度唯一性约束

每个 SCD2 维度必须同时满足：

1. `*_key` 代理键在全表唯一；
2. 同一自然键的 `(natural_key, effective_from)` 唯一；
3. 同一自然键最多一个 `is_current = 1`，且版本区间（半开区间 `[effective_from, effective_to)`）
   不得重叠、不得间断；
4. 同一自然键的 `version_number` 连续且唯一；
5. 当前版本的 `effective_to` 为 `NULL`；
6. `effective_from < effective_to`；
7. 事实表引用的代理键在维度历史中存在。

字段类表中标注的 `NK` 表示自然键，不代表该字段在整张 SCD2 表上全局唯一。

## 8. 事实表与汇总表设计

以下事实表粒度为强制定义。任何实现不得悄悄改变粒度；若粒度变化，必须新建表或升级文档与测试。

### 8.1 `dwd_freight_order_detail`

- **粒度**：一行 = 一个 `freight_order_detail` 在快照日 `dt` 结束时的状态。
- **唯一键**：`(dt, order_detail_id)`。
- **表类型**：按日累计快照事实。
- **来源**：`freight_order`、`freight_order_detail`、`freight_customer`、`freight_route` 等 ODS/DIM。
- **主要维度**：`order_date_key`、`freight_customer_key`、`origin_city_key`、`dest_city_key`、`sales_org_key`。
- **主要度量**：`package_count`、`weight_kg`、`volume_m3`、`declared_value`、
  `order_total_freight_amount`（订单级、非可加，禁止跨明细行直接求和）。
- **关键字段**：`order_id`、`order_detail_id`、订单/明细状态、订单创建时间、计划提货/送达时间、
  `is_cancelled`、`snapshot_date`、维度键、技术字段。
- **使用约束**：订单数按 `COUNT(DISTINCT order_id)`；重量/体积按明细行汇总；运费金额只在订单
  粒度去重后使用，避免一行订单有多条明细导致金额翻倍。

### 8.2 `dwd_freight_waybill_detail`

- **粒度**：一行 = 一个 `freight_waybill` 在快照日 `dt` 结束时的状态。
- **唯一键**：`(dt, waybill_id)`。
- **表类型**：按日累计快照事实。
- **来源**：`freight_waybill`、订单、车辆、司机、线路 ODS 与 DIM。
- **主要维度**：`freight_customer_key`、`vehicle_key`、`driver_key`、`route_key`、起终点城市键、
  承运组织键。
- **主要度量/派生**：
  - `pickup_delay_minutes`：实际提货 - 计划提货；
  - `delivery_delay_minutes`：实际签收/送达 - 计划送达；
  - `transit_minutes`：实际签收 - 实际提货；
  - `is_late_pickup`、`is_late_sign`、`is_cancelled`；
  - `tracking_event_cnt`、`exception_cnt`（如实现从明细预聚合且可对账）。
- **使用约束**：按 `dt` 取快照；跨日累计时间不得简单相加；同一运单每天一行，最新状态需取
  目标快照日而不是全表最大 `updated_at`。

### 8.3 `dwd_freight_tracking_event`

- **粒度**：一行 = 一个不可变的运输轨迹事件。
- **唯一键**：`event_id`；辅助唯一性 `(dt, tracking_id)`。
- **表类型**：事件事实。
- **来源**：`freight_tracking` ODS，关联运单和维度。
- **分区**：`dt = DATE(event_time)`。
- **主要维度**：`waybill_key`、`vehicle_key`、`driver_key`、`city_key`、事件日期键。
- **主要度量/标记**：`event_time`、`received_at`、`ingest_delay_seconds`、经纬度、
  `is_pickup_event`、`is_sign_event`、`is_late_event`。
- **使用约束**：事件不可变；重复事件按 `event_id` 去重；乱序到达不影响最终事件日期归属；
  轨迹里程推断不直接写回事实，另做派生表。

### 8.4 `dwd_passenger_ticket_detail`

- **粒度**：一行 = 一张 `passenger_ticket` 在快照日 `dt` 结束时的状态。
- **唯一键**：`(dt, ticket_id)`。
- **表类型**：按日累计快照事实。
- **来源**：`passenger_ticket`、`passenger_order`、`passenger_schedule`、`passenger_route`、
  站点与车辆 ODS/DIM。
- **主要维度**：`passenger_key`、`schedule_key`、`route_key`、`passenger_vehicle_key`、
  `origin_station_key`、`dest_station_key`、班次日期键、订单与订单渠道。
- **主要度量/标记**：`fare_amount`、`discount_amount`、`paid_amount`、`ticket_cnt`（每行 1）、
  `is_issued`、`is_checked_in`、`is_used`、`is_refunded`、`is_changed`、`is_cancelled`、
  `is_duplicate_purchase`（同乘客同班次多有效票的派生标记）。
- **使用约束**：一张车票每日一行；统计票量时不可跨日求和多天快照；退款/改签状态以目标快照日为准；
  收入不能简单用多日票面金额相加。

### 8.5 `dwd_passenger_checkin_detail`

- **粒度**：一行 = 一次连续检票尝试（一条 `passenger_checkin` 源记录）。
- **唯一键**：`checkin_id`；业务幂等键 `checkin_no`。
- **表类型**：事件事实。
- **来源**：`passenger_checkin` ODS，关联车票、班次、站点和乘客维度。
- **分区**：`dt = DATE(checkin_time)`。
- **主要维度**：`ticket_key`、`passenger_key`、`schedule_key`、`station_key`、
  检票日期键。
- **主要度量/标记**：`checkin_status`、`is_success`、`minutes_before_departure`、
  `is_outside_window`、`is_revoked`、`failure_reason`。
- **使用约束**：失败尝试也保留；成功检票指标只过滤 `checkin_status=SUCCESS`；
  同一车票重复成功为质量异常，不重复计数。

### 8.6 支撑事实表（同样需要明确粒度）

为了支持支付、退款和改签分析，Batch 2 还需设计以下支撑事实；它们是“至少”清单之外的补充：

| 表 | 粒度 | 唯一键 | 用途 |
| --- | --- | --- | --- |
| `dwd_freight_payment_detail` | 一行 = 一笔货运支付/退款/调整流水 | `payment_id`；渠道幂等键 | 运费实收、退款、支付成功率 |
| `dwd_passenger_order_detail` | 一行 = 一个乘客订单在 `dt` 结束时的状态 | `(dt, passenger_order_id)` | 客运订单、支付、部分退款状态 |
| `dwd_passenger_refund_detail` | 一行 = 一条退票处理记录 | `refund_id`；成功退款业务唯一约束 | 退款金额、退票率、退款失败分析 |
| `dwd_passenger_change_detail` | 一行 = 一条改签处理记录 | `change_id` | 改签率、差价收入、改签链路 |

支付/退款事实属于交易/状态事件，必须按支付/退款发生日期分区；不能把订单快照中的累计实付金额
重复计入每日现金流。

### 8.7 快速粒度对照

| 表 | 一行代表 | 是否可跨日直接求和 |
| --- | --- | --- |
| `dwd_freight_order_detail` | 一个订单明细在一天结束时的快照 | 否（先按 `dt` 和目标粒度去重） |
| `dwd_freight_waybill_detail` | 一个运单在一天结束时的快照 | 否（订单/运单计数按快照日取一次） |
| `dwd_freight_tracking_event` | 一条轨迹事件 | 是（事件计数可按日相加） |
| `dwd_passenger_ticket_detail` | 一张车票在一天结束时的快照 | 否（票量不可跨快照日累加） |
| `dwd_passenger_checkin_detail` | 一次检票尝试 | 是（按成功/失败分别计数） |

## 9. DWS 汇总表设计

### 9.1 `dws_freight_daily`

- **粒度**：一行 = 一个 `stat_date` 的货运日汇总。
- **唯一键**：`(dt, stat_date)`。
- **来源**：货运订单、运单、轨迹、支付、异常 DWD；DIM。
- **主要字段**：
  - 订单：`order_cnt`、`cancelled_order_cnt`、`cancellation_rate`；
  - 运单：`waybill_cnt`、`signed_waybill_cnt`、`on_time_pickup_cnt`、`late_sign_cnt`、
    `on_time_delivery_rate`、`avg_transit_minutes`；
  - 货量：`ordered_weight_kg`、`ordered_volume_m3`；
  - 收入：`gross_freight_amount`（按订单业务日期）、`paid_amount`（按支付成功日）、
    `refund_amount`（按成功退款日）、`net_paid_amount`；
  - 异常：`exception_cnt`、`resolved_exception_cnt`、`exception_rate`、`avg_resolution_minutes`；
  - 轨迹：`tracking_event_cnt`、`late_tracking_event_cnt`、`tracking_timeliness_rate`。
- **日期口径**：每个度量均按下表明确的事件/业务日期归属，不能混用“订单日”和“支付日”后
  不加说明。

### 9.2 `dws_freight_route_daily`

- **粒度**：一行 = 一个 `stat_date` + 一个货运线路维度 `route_key`。
- **唯一键**：`(dt, stat_date, route_key)`。
- **来源**：`dwd_freight_waybill_detail`、订单、异常、支付；线路维度。
- **主要指标**：`waybill_cnt`、`order_cnt`、`weight_kg`、`gross_freight_amount`、
  `paid_amount`、`on_time_rate`、`late_sign_cnt`、`exception_cnt`、`avg_transit_minutes`。
- **空维度处理**：运单尚未分配线路时使用 `route_key = -1`（未知成员），不得静默丢弃。

### 9.3 `dws_passenger_daily`

- **粒度**：一行 = 一个 `stat_date` 的客运日汇总。
- **唯一键**：`(dt, stat_date)`。
- **来源**：`dwd_passenger_order_detail`、`dwd_passenger_ticket_detail`、
  `dwd_passenger_checkin_detail`、退款、改签 DWD。
- **主要指标**：
  - 订单：`order_cnt`、`paid_order_cnt`、`cancelled_order_cnt`、`paid_amount`；
  - 车票：`ticket_issued_cnt`、`ticket_gross_amount`、`valid_ticket_cnt`；
  - 检票：`checkin_success_cnt`、`checkin_rate`、`no_show_cnt`；
  - 退票：`refund_cnt`、`refund_amount`、`refund_fee_amount`、`refund_rate`；
  - 改签：`change_cnt`、`completed_change_cnt`、`change_fee_amount`、`fare_difference_income`；
  - 乘客：`paying_passenger_cnt`、`duplicate_purchase_passenger_cnt`。
- **使用约束**：订单金额与车票票面金额可能重复，收入类 ADS 只选择一个主口径，并在字段注释中
  明确；日快照票量不可跨日累加。

### 9.4 `dws_passenger_schedule_daily`

- **粒度**：一行 = 一个 `stat_date` + 一个班次 `schedule_id`。
- **唯一键**：`(dt, stat_date, schedule_id)`。
- **`stat_date` 口径**：班次计划发车日期，而非数据抽取日。
- **来源**：班次、车票、检票、退款/改签 DWD；车辆、线路、站点 DIM。
- **主要指标**：`planned_capacity`、`sold_ticket_cnt`、`valid_ticket_cnt`、`refunded_ticket_cnt`、
  `checkin_success_cnt`、`load_factor`、`checkin_rate`、`is_delayed`、`delay_minutes`、
  `is_cancelled`、`on_time_flag`。
- **上座率口径**：截至统计日有效的未退/未改签车票数 ÷ 计划座位数；取消班次不进入正常上座率，
  单独统计为取消。是否包含儿童/占座票需在 Batch 2 固化。

## 10. ADS 应用表设计

所有 ADS 表按 `dt` 分区，数据源只允许 DWS（例外需文档说明）并保留源指标字段，供 API/看板使用。

### 10.1 `ads_freight_overview`

- **粒度**：一行 = 一个 `stat_date` 的货运经营总览。
- **唯一键**：`(dt, stat_date)`。
- **来源**：`dws_freight_daily`。
- **指标**：订单量、运单量、取消率、货量、毛运费、实收、退款、净实收、准时率、晚签率、
  异常数、异常率、轨迹及时率。
- **使用**：经营看板首页与 ADS API。

### 10.2 `ads_passenger_overview`

- **粒度**：一行 = 一个 `stat_date` 的客运经营总览。
- **唯一键**：`(dt, stat_date)`。
- **来源**：`dws_passenger_daily`。
- **指标**：订单量、售票量、票款毛额、实付、退款额、净票款、检票量、检票率、退票率、
  改签量、重复购票人数、当日班次取消/延误情况（可从班次日汇总派生）。
- **使用**：客运经营看板。

### 10.3 `ads_route_operation`

- **粒度**：一行 = 一个 `stat_date` + 一个 `transport_mode` + 一个 `route_key`。
- **唯一键**：`(dt, stat_date, transport_mode, route_key)`。
- **来源**：`dws_freight_route_daily`、`dws_passenger_schedule_daily` 经线路维度汇总。
- **指标**：订单量/班次量、货量或售票量、收入、准时率、取消率、异常/退票情况、
  平均运输时长或平均延误分钟。
- **使用**：线路运营对比与排名；货运/客运指标在共同列中保留空值或分别命名字段，禁止把不可比的
  货量/客运量放进同一可加字段。

### 10.4 `ads_transport_exception`

- **粒度**：一行 = 一个 `stat_date` + `handling_org_key` + `route_key` + `exception_type`。
- **唯一键**：`(dt, stat_date, handling_org_key, route_key, exception_type)`。
- **来源**：货运异常 DWD + 运单/组织/线路 DIM；可补充轨迹延迟标记。
- **指标**：异常数量、异常率、未关闭数量、严重及以上数量、平均解决分钟数、上报及时率。
- **使用**：异常监控、组织责任跟踪与 AI 质量诊断的上游证据。

### 10.5 `ads_passenger_schedule_monitor`

- **粒度**：一行 = 一个 `stat_date` + 一个 `schedule_id`。
- **唯一键**：`(dt, stat_date, schedule_id)`。
- **来源**：`dws_passenger_schedule_daily` 与班次/车辆/线路 DIM。
- **指标**：计划容量、已售、有效票、检票数、上座率、检票率、退票数、延误分钟、班次状态、
  `is_underfilled`、`is_delay_risk` 等标记。
- **使用**：班次运营监控与阈值告警；不直接修改班次业务状态。

## 11. 指标定义

### 11.1 货运核心指标

| 指标 | 定义 | 分子/分母或公式 | 日期口径 |
| --- | --- | --- | --- |
| `order_cnt` | 当日新增货运订单数 | `COUNT(DISTINCT order_id)` | 订单 `order_date` |
| `cancelled_order_cnt` | 当日新增订单中已取消数 | `COUNT(DISTINCT CASE WHEN is_cancelled THEN order_id END)` | 订单 `order_date`，状态取统计日快照 |
| `cancellation_rate` | 取消率 | 取消订单数 / 新增订单数；分母为 0 时为 NULL，不伪装成 0 | 订单 `order_date` |
| `waybill_cnt` | 当日新增运单数 | `COUNT(DISTINCT waybill_id)` | 运单创建业务日期 |
| `ordered_weight_kg` | 下达订单的货物重量 | 明细 `weight_kg` 求和（目标日订单） | 订单 `order_date` |
| `gross_freight_amount` | 订单记录的毛运费 | 订单级金额去重求和，取消订单是否计入由字段口径说明；默认统计有效订单 | 订单 `order_date` |
| `paid_amount` | 成功支付净流入 | 成功支付流水 - 已成功退款流水，按币种；排除失败/关闭 | 支付/退款完成日期 |
| `collection_rate` | 日现金回收率（非 cohort） | 当日 `paid_amount` / 当日新增订单 `gross_freight_amount`；不等于真实账龄回收率 | 同一天两个业务日期，需在标签注明 |
| `on_time_pickup_rate` | 准时提货率 | 实际提货 ≤ 计划提货的运单数 / 有提货时间的已执行运单数 | 运单计划提货日 |
| `on_time_delivery_rate` | 准时签收率 | 实际签收 ≤ 计划送达的已签收运单数 / 已签收运单数 | 计划送达日或签收日，字段注释固定一个 |
| `late_sign_cnt` | 晚签运单数 | 实际签收 > 计划送达的已签收运单数 | 签收日 |
| `avg_transit_minutes` | 平均运输时长 | 已签收运单 `transit_minutes` 的算术平均 | 签收日 |
| `exception_rate` | 异常率 | 发生异常的运单或订单数 / 对应分母有效运单/订单数；字段注明实体粒度 | 异常发生日 |
| `avg_resolution_minutes` | 平均异常解决时长 | `resolved_at - occurred_at` 的平均，排除未解决 | 解决日 |
| `tracking_timeliness_rate` | 轨迹上报及时率 | `ingest_delay_seconds <= SLA` 的轨迹事件数 / 总轨迹事件数 | 事件日期 |

`on_time_delivery_rate` 的日期归属必须在表注释中选择“按计划送达日”或“按实际签收日”，
同一 ADS 指标不得混用两个日期口径。

### 11.2 客运核心指标

| 指标 | 定义 | 分子/分母或公式 | 日期口径 |
| --- | --- | --- | --- |
| `order_cnt` | 客运订单数 | `COUNT(DISTINCT passenger_order_id)` | 订单创建日 |
| `paid_order_cnt` | 已支付订单数 | 支付成功订单去重计数 | 订单支付日 |
| `ticket_issued_cnt` | 出票量 | 当日首次出票的车票数 | 出票日 |
| `ticket_gross_amount` | 票面销售额（毛额） | 当日出票车票 `fare_amount` 求和，含后续退/改签票，不重复按票号计 | 出票日 |
| `paid_amount` | 订单实付金额 | 订单 `paid_amount` 去重求和；若一张订单多票，不得按票重复累加 | 订单支付日 |
| `refund_cnt` | 成功退票数 | `SUCCEEDED` 退款对应车票去重计数 | 退款完成日 |
| `refund_amount` | 成功退款金额 | `SUCCEEDED.refund_amount` 求和 | 退款完成日 |
| `refund_rate` | 退票率 | 当日成功退票数 / 当日出票数（明确为同日比率，不等于 cohort 累计退票率） | 同日退票/出票 |
| `change_cnt` | 改签记录数 | 完成的改签记录去重计数 | 改签完成日 |
| `completed_change_cnt` | 成功改签数 | `change_status=COMPLETED` 去重计数 | 改签完成日 |
| `fare_difference_income` | 改签差价收入 | 正差价合计减去负差价退款合计，按完成日 | 改签完成日 |
| `checkin_success_cnt` | 成功检票数 | `checkin_status=SUCCESS` 的记录数；重复成功先去重 | 检票日 |
| `checkin_rate` | 检票率 | 成功检票车票数 / 对应班次有效未退车票数 | 班次计划发车日 |
| `no_show_cnt` | 未乘数 | 有效已出票但无成功检票且班次已出发的车票数 | 班次发车日 |
| `load_factor` | 上座率 | 有效（未退/未改签）已售座位数 / 计划容量；取消班次不计入正常上座率 | 班次发车日/统计日 |
| `schedule_cancel_rate` | 班次取消率 | 取消班次数 / 计划班次数 | 计划发车日 |
| `schedule_on_time_rate` | 班次准点率 | `delay_minutes <= 阈值` 且未取消班次 / 实际发车班次数；阈值在 Batch 2 固化 | 计划发车日 |
| `duplicate_purchase_passenger_cnt` | 重复购票乘客数 | 同乘客同班次持有多张有效票的去重乘客数；仅监测，不自动阻断 | 出票日 |
| `checkin_success` 去重键 | 成功检票唯一性 | 每张车票最多一次 `SUCCESS`，按车票去重 | 检票事件日 |

金额口径原则见 11.3；改签链分析必须使用有效票/最终票链路，避免把原票和新票重复当作有效票。

### 11.3 现金流与收入口径

**口径原则**：本项目所有金额指标均为现金/业务量口径，不是会计收入；不得把净现金流入
直接称为“收入”而不加限定。货运/客运均不涉及收入确认、权责发生制或税务口径。

| 概念 | 定义 | 计算基准日期 |
| --- | --- | --- |
| 订单记录金额 `gross_order_amount` | 订单上的记录运费 / 票面汇总 | 订单创建日 |
| 票面金额 `ticket_face_amount` | 出票车票票面合计（含后续退改签票） | 出票日 |
| 成功支付金额 `successful_payment_amount` | `SUCCEEDED` 且类型 `PAYMENT` 的金额合计 | 支付成功日 |
| 成功退款金额 `successful_refund_amount` | `SUCCEEDED` 且类型 `REFUND` 的金额合计 | 退款完成日 |
| 冲正金额 `reversal_amount` | `REVERSED`/`REVERSAL` 流水金额合计 | 冲正完成日 |
| 净现金流入 `net_cash_collected` | 成功支付 − 成功退款 − 冲正 | 现金事件日 |
| 改签差价净额 `change_fare_difference_net` | 正差价（补款）− 负差价（退款），不含手续费 | 改签完成日 |
| 货运结算金额 `freight_settlement_amount` | 运输完成后进入结算的运费（规划） | 结算完成日 |

事件日期口径清单（每个金额指标必须声明使用哪一个）：

- 订单创建日：订单量、订单记录金额；
- 支付成功日：成功支付金额；
- 退款完成日：成功退款金额；
- 改签完成日：改签差价净额、改签手续费；
- 运输完成日（签收日/到达日）：运输完成量、时效指标；
- 结算完成日（规划）：货运结算金额。

DWS/ADS 字段命名必须体现口径（如 `*_paid_amount`、`*_net_cash_amount`、
`*_gross_amount`），不得将“净现金流入”命名为 `revenue`。

### 11.4 通用指标注意事项

1. 分母为 0 时，比率返回 `NULL`，不能返回 0 冒充“0%”。
2. 计数先按业务键去重，再求和；禁止“先算每日快照总和再除”。
3. 取消、退款、改签、重复、迟到必须有显式过滤条件与注释。
4. 金额汇总必须区分毛额、实收、退款和净额。
5. 比值指标应保留分子和分母，便于 ADS 与质量检查复算。
6. 所有指标需要定义业务日期字段；ADS 表字段注释必须写明日期口径。

## 12. 质量门禁与对账

各层发布前的最小检查：

| 节点 | 检查 |
| --- | --- |
| ODS 落地后 | 源/ODS 行数、主键重复、非空关键字段、金额范围、抽取水位连续性 |
| DIM 发布前 | 当前版本唯一、自然键唯一、SCD 版本区间不重叠、代理键非空、维度成员完整 |
| DWD 发布前 | 事实唯一键、维度键可解析、时间逻辑、金额/重量合法性、事件去重 |
| DWS 发布前 | 与 DWD 分子/分母复算、快照不可跨日重复、日汇总唯一 |
| ADS 发布前 | 与 DWS 对账、空值/分母为零处理、指标方向合理性、敏感字段检查 |
| 跨层 | 订单/运单/车票主键覆盖、金额净额对账、批流指标差异在阈值内 |

质量失败时，目标分区不发布，保留上一成功版本，并生成失败明细。

## 13. 批流一致性

- 实时表与离线表使用相同的业务键和事件 ID，但实时表可以是独立存储。
- 实时日累计与离线 DWS 按相同日期和指标口径对账；窗口未关闭和迟到事件造成的时间差异必须
  可解释。
- 离线批处理是最终口径；实时结果可以更新展示，但不能反向修改离线结果。
- 流式状态 TTL、watermark 和允许迟到阈值在 Batch 6 固化，并与本文件的回溯策略对齐。

## 14. 待验证与开放问题

1. Hive/Spark 的具体版本、Hive 外部表与 Parquet 的兼容性尚未验证。
2. ODS 是否引入 CDC（如 Debezium）以及物理删除捕获方式，需在 Batch 4/5 决定。
3. 订单金额在明细间是否需要分摊；当前设计禁止直接跨明细行求和订单总额。
4. 快照事实每日全量存储的体积与保留周期需要根据 Batch 1 数据规模评估。
5. 客运退款、改签差价的最终展示口径需与 Batch 1 实现联调确认（现金口径原则已定）。
6. 班次延误阈值、轨迹及时性 SLA、异常率告警阈值需在 Batch 2/7 数据验证后确定。
7. 日期时区在跨日运输和跨零点班次中的归属需通过专门测试场景验证。

已解决：SCD2 当前版本 `effective_to` 已统一为 `NULL`（见 7.2）。
