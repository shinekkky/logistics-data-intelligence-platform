# 数据字典（Batch 0.1 修订稿）

> 文档状态：Batch 0.1 源数据模型与业务语义修订（仍未实现）
>
> 适用对象：未来 MySQL 8 业务源库 `logistics_source` 与仓库维度层的逻辑模型
>
> 重要说明：本字典用于指导 Batch 1 源库和 Batch 2 数仓模型实现。字段、枚举和约束尚未
> 经过真实数据库执行验证；Batch 1/2 将根据实现与测试结果继续细化。所有示例均为
> **示意性合成值**，不代表真实客户、乘客或交易。

相对 Batch 0 初稿的修订范围：

1. 新增源主数据实体 `source_city`、`source_organization`；源库与数仓维度解耦；
2. 全部源表外键改指源实体，移除业务表对 `dim_*` 对象的依赖；
3. 新增完整关系矩阵，明确每张表的粒度、主键、自然键、唯一约束和外键；
4. 修正唯一键语义：`freight_order_detail` 组合唯一、`freight_payment` 渠道组合唯一、
   可空唯一列的 NULL 策略；
5. 新增 `passenger_seat_allocation` 座位分配实体与 MySQL 8 生成列唯一键方案；
6. 客户维度拆分为 `dim_freight_customer` 与 `dim_passenger`；
7. 明确支付/退款/改签金额语义、现金流与收入口径区分；
8. SCD2 采用半开区间 `[effective_from, effective_to)`，当前版本 `effective_to` 统一为 `NULL`；
9. 新增 MySQL 8 实现要点与业务不变量执行主体（约束归属）矩阵。

## 1. 约定

### 1.1 命名与类型

- 表名和字段名使用 `snake_case`；主键统一以 `_id` 结尾，业务编号以 `_no` 结尾。
- 源库主键使用 `BIGINT`；维度表使用 `BIGINT` 代理键 `*_key`，并保留源业务键。
- 金额使用 `DECIMAL(18,2)`，重量使用 `DECIMAL(12,3)`，体积使用 `DECIMAL(12,4)`，
  经纬度使用 `DECIMAL(10,6)`。
- 业务时间使用 `DATETIME`，按 `Asia/Shanghai` 解释；日期使用 `DATE`；不使用字符串保存时间。
  源库 `DATETIME` 不携带时区，时区语义由应用与 ETL 约定（见第 7 章）。
- 金额不能使用浮点类型；所有金额字段均以人民币 `CNY` 为初始范围。
- 状态字段使用大写英文枚举；枚举最终以 Batch 1 的 `CHECK`/字典表校验和测试为准。
- 所有源表包含 `created_at`；可更新表包含 `updated_at`。是否允许为空在字段表中明确。
- 敏感字段只保存哈希或脱敏值；本文示例不得用于构造真实身份数据。
- **源库自治**：业务源表的外键只指向源库实体（业务表、源主数据或自引用），
  不指向任何数仓对象（`ods_*`/`dim_*`/`dwd_*` 等）。源主数据由源库统一维护。

### 1.2 字段表头说明

| 列 | 含义 |
| --- | --- |
| 字段 | 数据库字段名 |
| 类型 | 建议的 MySQL 8 逻辑类型 |
| 可空 | “是”表示允许 `NULL`，“否”表示 `NOT NULL` |
| 键 | 见 1.3 键类型说明 |
| 含义 | 业务含义 |
| 示例 | 仅用于说明格式的合成值 |
| 业务约束 | 值域、关系、状态或一致性要求 |

### 1.3 键类型与唯一性语义

| 标记 | 含义 | 实现层 |
| --- | --- | --- |
| `PK` | 主键 | 数据库主键约束 |
| `UK` | 单列唯一键：**真实数据库唯一约束**，不是仅业务建议 | 数据库唯一索引 |
| `NK` | 自然键/业务键：参与唯一性的业务标识；SCD2 维度中不代表全表唯一，唯一约束为 `(自然键, effective_from)`；明细行号等局部键的唯一范围在约束列说明 | 数据库组合唯一索引或逻辑规则 |
| `FK` | 外键：真实数据库外键或等价完整性校验 | 数据库外键（InnoDB） |
| `GK` | 生成列唯一键：由 MySQL 8 生成列 + 唯一索引实现的条件唯一（活跃座位、成功退款等） | 数据库生成列 + 唯一索引 |

唯一性分层：

1. **单列唯一键（UK）**：如 `order_no`、`event_id`，由数据库唯一索引强制。
2. **组合唯一键**：如 `(order_id, line_no)`、`(payment_channel, channel_transaction_id)`，
   由数据库组合唯一索引强制；组件字段不单独全局唯一。
3. **业务幂等键**：如 `event_id`、`checkin_no`、渠道流水号，用于重复提交去重。
4. **逻辑唯一规则**：无法用普通唯一索引表达的业务唯一性（如“同一车票至多一次成功退款”），
   通过生成列唯一键（GK）、事务或数据质量检查保障，执行主体在 7.2 矩阵中明确。
5. **非唯一索引**：仅为查询性能服务，不承担唯一性语义。

**可空唯一列的 MySQL 8 行为**：唯一索引中多个 `NULL` 值互不冲突。因此可空唯一字段
**不能单独**防止重复业务记录。每张含可空唯一字段的表必须定义 NULL 策略（该表何时允许
NULL、NULL 记录如何去重、是否需要 GK/CHECK/质量检查兜底），见第 7.3 节与各表约束列。

### 1.4 公共约束

1. 所有业务编号 `*_no` 在对应表内唯一，不允许仅靠自增 ID 与外部系统交互。
2. 源库外键只指向源实体；跨库/跨层引用一律禁止。数仓层使用逻辑引用与质量规则。
3. 所有状态迁移必须符合 [business_requirements.md](business_requirements.md) 的状态机。
4. `created_at <= updated_at`；实际时间不得早于其业务前提（如签收早于提货需标记异常）。
5. 金额字段非负，除明确允许为负的差额/调整字段；合计金额需满足表内业务校验。
6. 允许取消的记录必须保留，并通过状态和取消原因表达，不能物理删除。
7. 枚举值以本文列出的候选值为基线，Batch 1 通过数据库 `CHECK`/字典表或应用层校验固化。
8. 起点与终点（城市/站点）不得相同，除非某个具体业务场景在本文明确允许。

## 2. 实体关系概览与关系矩阵

### 2.1 源实体总览（表属性矩阵）

| 表 | 业务域 | 粒度（一行 = …） | 主键 | 自然键/业务键 | 唯一约束 | 主要外键 |
| --- | --- | --- | --- | --- | --- | --- |
| `source_city` | 源主数据 | 一个源系统城市 | `city_id` | `city_code` | UK `city_code` | - |
| `source_organization` | 源主数据 | 一个源系统组织 | `organization_id` | `org_code` | UK `org_code` | 自引用 `parent_org_id` |
| `freight_customer` | 货运 | 一个货运客户 | `customer_id` | `customer_code` | UK `customer_code` | - |
| `freight_order` | 货运 | 一次货运订单 | `order_id` | `order_no` | UK `order_no` | 客户、组织、起终城市 |
| `freight_order_detail` | 货运 | 一个订单货物明细行 | `order_detail_id` | `(order_id, line_no)` | 组合 UK `(order_id, line_no)` | 订单 |
| `freight_waybill` | 货运 | 一个运单 | `waybill_id` | `waybill_no` | UK `waybill_no` | 订单、车辆、司机、线路、起终城市 |
| `freight_vehicle` | 货运 | 一辆货运车辆 | `vehicle_id` | `vehicle_no` | UK `vehicle_no`、UK `plate_no` | 组织、当前城市 |
| `freight_driver` | 货运 | 一名货运司机 | `driver_id` | `driver_no` | UK `driver_no`、UK `driver_license_no_hash` | 组织 |
| `freight_route` | 货运 | 一条货运线路 | `route_id` | `route_code` | UK `route_code` | 起终城市 |
| `freight_tracking` | 货运 | 一条轨迹事件 | `tracking_id` | `event_id` | UK `event_id` | 运单、城市 |
| `freight_payment` | 货运 | 一笔支付/退款/调整/冲正流水 | `payment_id` | `payment_no` | UK `payment_no`；组合 UK `(payment_channel, channel_transaction_id)` | 订单、运单（可空）、客户、被冲正流水 |
| `freight_exception` | 货运 | 一个运输异常 | `exception_id` | `exception_no` | UK `exception_no` | 订单、运单（可空）、处理组织 |
| `passenger_info` | 客运 | 一名乘客 | `passenger_id` | `passenger_no` | UK `passenger_no`、UK `id_number_hash` | - |
| `passenger_order` | 客运 | 一次购票订单 | `passenger_order_id` | `order_no` | UK `order_no` | 乘客 |
| `passenger_ticket` | 客运 | 一张车票 | `ticket_id` | `ticket_no` | UK `ticket_no` | 订单、乘客、班次、上/下车站、改签来源票 |
| `passenger_schedule` | 客运 | 一个班次服务实例 | `schedule_id` | `schedule_code` | UK `schedule_code` | 线路、车辆（可空）、起终站 |
| `passenger_route` | 客运 | 一条客运线路 | `route_id` | `route_code` | UK `route_code` | 起终城市 |
| `passenger_station` | 客运 | 一个客运站点 | `station_id` | `station_code` | UK `station_code` | 城市 |
| `passenger_checkin` | 客运 | 一次检票尝试 | `checkin_id` | `checkin_no` | UK `checkin_no`；GK 成功检票键 | 车票、乘客、班次、站点 |
| `passenger_refund` | 客运 | 一次退票处理记录 | `refund_id` | `refund_no` | UK `refund_no`；组合 UK `(refund_channel, channel_refund_id)`；GK 成功退款键 | 车票、订单 |
| `passenger_change` | 客运 | 一次改签记录 | `change_id` | `change_no` | UK `change_no` | 原票、新票（可空）、乘客 |
| `passenger_vehicle` | 客运 | 一辆客运车辆 | `passenger_vehicle_id` | `vehicle_no` | UK `vehicle_no`、UK `plate_no` | 组织、当前站点 |
| `passenger_seat_allocation` | 客运 | 一次座位分配生命周期 | `allocation_id` | -（以 `allocation_id` 追溯） | GK `active_seat_key` | 班次、车票 |

### 2.2 关系矩阵（父实体 → 子实体）

| # | 父实体 | 子实体.字段 | 基数 | 实现方式 | 业务规则 |
| --- | --- | --- | --- | --- | --- |
| 1 | `source_organization` | `source_organization.parent_org_id` | 1:N | 自引用 FK | 父子层级；不得自引用；不得成环（应用+质量检查） |
| 2 | `source_city` | `freight_order.origin_city_id` / `dest_city_id` | 1:N | FK ×2 | 起点城市 ≠ 终点城市（CHECK） |
| 3 | `source_city` | `freight_waybill.origin_city_id` / `dest_city_id` | 1:N | FK ×2 | 同上 |
| 4 | `source_city` | `freight_tracking.city_id` | 1:N | FK（可空） | 轨迹事件所在城市可未知 |
| 5 | `source_city` | `freight_vehicle.current_city_id` | 1:N | FK（可空） | 车辆当前位置可未知 |
| 6 | `source_city` | `freight_route.origin_city_id` / `dest_city_id` | 1:N | FK ×2 | 线路起终点必须有效且不同 |
| 7 | `source_city` | `passenger_route.origin_city_id` / `dest_city_id` | 1:N | FK ×2 | 同上 |
| 8 | `source_city` | `passenger_station.city_id` | 1:N | FK | 站点必须归属有效城市 |
| 9 | `source_organization` | `freight_order.sales_org_id` | 1:N | FK | 订单销售/归属组织 |
| 10 | `source_organization` | `freight_vehicle.operator_org_id` | 1:N | FK | 车辆运营归属 |
| 11 | `source_organization` | `freight_driver.org_id` | 1:N | FK | 司机所属组织 |
| 12 | `source_organization` | `freight_exception.handling_org_id` | 1:N | FK（可空） | 异常处理组织可未指派 |
| 13 | `source_organization` | `passenger_vehicle.operator_org_id` | 1:N | FK | 客运车辆运营归属 |
| 14 | `freight_customer` | `freight_order.customer_id` | 1:N | FK | 一个客户多个订单；客户只能停用不能删除 |
| 15 | `freight_order` | `freight_order_detail.order_id` | 1:N（至少 1） | FK | 订单至少一条明细；行号订单内唯一（组合 UK） |
| 16 | `freight_order` | `freight_waybill.order_id` | 1:N（0..N） | FK | 允许拆单为多个运单；运单必须属于唯一订单 |
| 17 | `freight_order` | `freight_payment.order_id` | 1:N | FK | 一个订单多次支付/退款/调整/冲正流水 |
| 18 | `freight_waybill` | `freight_tracking.waybill_id` | 1:N | FK | 事件可乱序/重复；`event_id` 幂等去重 |
| 19 | `freight_waybill` | `freight_exception.waybill_id` | 1:N | FK（可空） | 订单级异常允许无运单；异常关闭不关闭运单 |
| 20 | `freight_waybill` | `freight_payment.waybill_id` | 1:N（0..N） | FK（可空） | 支持分批结算；必须与订单一致（质量检查） |
| 21 | `freight_vehicle` | `freight_waybill.vehicle_id` | 1:N | FK | 同一车辆时间不重叠执行多个运单（应用+质量） |
| 22 | `freight_driver` | `freight_waybill.driver_id` | 1:N | FK | 同一司机时间不重叠执行多个运单（应用+质量） |
| 23 | `freight_route` | `freight_waybill.route_id` | 1:N | FK（可空） | 未分配线路时为空；分配后必填（质量检查） |
| 24 | `freight_payment` | `freight_payment.reversal_of_payment_id` | 1:N | 自引用 FK | `REVERSAL` 必须引用被冲正原流水（CHECK） |
| 25 | `passenger_info` | `passenger_order.passenger_id` | 1:N | FK | 一个乘客多个订单 |
| 26 | `passenger_order` | `passenger_ticket.passenger_order_id` | 1:N（至少 1） | FK | 一个订单可购买多张票；一张票只属于一个订单 |
| 27 | `passenger_info` | `passenger_ticket.passenger_id` | 1:N | FK | 冗余直连用于完整性校验；必须与订单乘客一致（质量检查） |
| 28 | `passenger_route` | `passenger_schedule.route_id` | 1:N | FK | 班次必须属于有效线路 |
| 29 | `passenger_vehicle` | `passenger_schedule.vehicle_id` | 1:N | FK（可空） | 未分配可空；发车前应非空（质量检查）；同一车辆同时段不重叠（应用+质量） |
| 30 | `passenger_station` | `passenger_schedule.origin_station_id` / `dest_station_id` | 1:N | FK ×2 | 起终点站不得相同（CHECK） |
| 31 | `passenger_schedule` | `passenger_ticket.schedule_id` | 1:N | FK | 一张车票恰好属于一个班次 |
| 32 | `passenger_schedule` | `passenger_seat_allocation.schedule_id` | 1:N | FK | 班次的全部座位分配记录 |
| 33 | `passenger_ticket` | `passenger_seat_allocation.ticket_id` | 1:N | FK | 同一班次同一座位至多一条 `ACTIVE` 分配（GK 唯一） |
| 34 | `passenger_ticket` | `passenger_checkin.ticket_id` | 1:N | FK | 多次失败尝试；至多一次成功（GK 成功检票键） |
| 35 | `passenger_station` | `passenger_checkin.station_id` | 1:N | FK | 检票站点应为车票上车站（质量检查） |
| 36 | `passenger_info` | `passenger_checkin.passenger_id` | 1:N | FK | 必须与车票乘客一致（质量检查） |
| 37 | `passenger_ticket` | `passenger_refund.ticket_id` | 1:N | FK | 多次尝试；至多一次成功（GK 成功退款键） |
| 38 | `passenger_order` | `passenger_refund.passenger_order_id` | 1:N | FK | 必须与车票订单一致（质量检查） |
| 39 | `passenger_ticket` | `passenger_change.original_ticket_id` | 1:N | FK | 原票改签完成后进入 `CHANGED` 终态，故作为原票至多一次完成改签 |
| 40 | `passenger_ticket` | `passenger_change.new_ticket_id` | 1:N | FK（可空） | 作为新票至多一次；完成前可空（CHECK） |
| 41 | `passenger_ticket` | `passenger_ticket.changed_from_ticket_id` | 1:N | 自引用 FK | 改签链：原票 → 新票；不得等于自身 |
| 42 | `passenger_station` | `passenger_vehicle.current_station_id` | 1:N | FK（可空） | 车辆当前位置可未知 |

### 2.3 多对多（N:M）关系说明

本模型中不存在未解析的 N:M 关系：

- **乘客 ↔ 班次**（多乘客 × 多班次）在业务上呈 N:M，由 `passenger_ticket` 作为关联实体
  化解为两个 1:N（乘客 1:N 车票、班次 1:N 车票），车票行即关联记录，并携带票价与状态。
- **车辆 ↔ 运单/班次** 的时间维度复用：运单/班次本身就是关联实体（带分配时间与状态），
  不另建关联表；“同一车辆/司机时间不重叠”由应用事务与质量检查保障（见 7.2）。
- **车票 ↔ 退款/改签/检票** 均为 1:N 历史记录，唯一性（如至多一次成功）用生成列唯一键约束。

### 2.4 ER 概览图

```text
source_city 1 ── N (freight_order / freight_waybill / freight_route / freight_tracking /
                     freight_vehicle.current / passenger_route / passenger_station /
                     passenger_vehicle.current)
source_organization 1 ── N (freight_order.sales / freight_vehicle / freight_driver /
                     freight_exception.handling / passenger_vehicle) ；自引用父子层级

freight_customer 1 ── N freight_order 1 ── N freight_order_detail   (UK: order_id+line_no)
                              │
                              ├── N freight_waybill 1 ── N freight_tracking (UK: event_id)
                              │          ├── N freight_exception
                              │          └── N freight_payment（可空运单）
                              └── N freight_payment (UK: payment_no; UK: channel+txn)

passenger_info 1 ── N passenger_order 1 ── N passenger_ticket (UK: ticket_no)
                                                 │
    passenger_route 1 ── N passenger_schedule    ├── N passenger_checkin (≤1 成功, GK)
             │                 │                 ├── N passenger_refund  (≤1 成功, GK)
             │                 └── N passenger_seat_allocation (GK: 班次+座位 唯一活跃)
             │                        │
             └── N passenger_ticket   └── N:1 passenger_vehicle
passenger_ticket 自引用改签链 (changed_from_ticket_id) ；passenger_change 关联原票/新票
```

## 3. 源主数据表

源主数据是操作型参考数据，由源库统一维护，是业务表外键的唯一目标。数仓维度
（第 6 章）由 ETL 从这里独立构建；源 ID 与仓库代理键是两套标识，不得混用。

### 3.1 `source_city`

- 粒度：一行一个源系统城市。
- 主键：`city_id`。自然键：`city_code`（表内唯一）。
- 关系：被货运/客运业务表的城市字段引用（见关系矩阵 2–8）。
- 状态：停用城市保留，历史记录继续可解析。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `city_id` | BIGINT | 否 | PK | 源系统城市内部 ID | `310100` | 源库内唯一 |
| `city_code` | VARCHAR(32) | 否 | UK | 城市业务编码 | `CITY-SHA` | 表内唯一；创建后不修改 |
| `city_name` | VARCHAR(64) | 否 | - | 城市名称 | `上海` | 去除首尾空格后非空 |
| `province_code` | VARCHAR(32) | 是 | - | 省级行政区编码 | `31` | 建议填充；编码体系版本化 |
| `province_name` | VARCHAR(64) | 是 | - | 省级名称 | `上海` | 与编码一致（质量检查） |
| `country_code` | VARCHAR(8) | 否 | - | 国家编码 | `CN` | ISO 3166-1 alpha-2；本期固定 `CN` |
| `city_level` | VARCHAR(20) | 是 | - | 城市等级 | `TIER_1` | `TIER_1/TIER_2/TIER_3/TIER_4/TIER_5/OTHER`，可空 |
| `status` | VARCHAR(20) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 每次有效变更刷新 |

业务约束：城市名称不得作为外键使用；引用方必须通过 `city_id` 解析；停用城市
（`INACTIVE`）不得被新建业务记录引用，但历史记录保留引用。

### 3.2 `source_organization`

- 粒度：一行一个源系统组织。
- 主键：`organization_id`。自然键：`org_code`（表内唯一）。
- 关系：被货运/客运业务表的组织字段引用；自引用构成组织树。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `organization_id` | BIGINT | 否 | PK | 源系统组织内部 ID | `30001` | 源库内唯一 |
| `org_code` | VARCHAR(32) | 否 | UK | 组织业务编码 | `ORG-SHA-OPS` | 表内唯一；创建后不修改 |
| `org_name` | VARCHAR(128) | 否 | - | 组织名称 | `示例华东运营部` | 合成名称 |
| `parent_org_id` | BIGINT | 是 | FK | 上级组织 | `30000` | 引用 `source_organization`（自引用）；不得等于自身（CHECK）；根组织为空 |
| `org_type` | VARCHAR(32) | 否 | - | 组织类型 | `OPERATIONS` | `HEADQUARTERS/SALES/OPERATIONS/FINANCE/STATION` |
| `region_code` | VARCHAR(32) | 是 | - | 区域编码 | `EAST` | 与 `source_city` 区域体系对齐 |
| `status` | VARCHAR(20) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 每次有效变更刷新 |

业务约束：组织层级不得成环（应用校验 + 数据质量检查，数据库层无法直接表达）；
停用组织不得被新建业务记录引用，历史业务记录保留有效组织引用。

## 4. 货运业务源表

### 4.1 `freight_customer`

- 粒度：一行一个货运客户（企业或个人货主）。
- 主键：`customer_id`。自然键：`customer_code`。
- 关系：一个客户对应多个 `freight_order`、`freight_payment`。
- 隐私：联系人手机仅保存脱敏值，不保存明文。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `customer_id` | BIGINT | 否 | PK | 客户内部 ID | `10001` | 自增或雪花 ID，全局唯一 |
| `customer_code` | VARCHAR(32) | 否 | UK | 客户业务编号 | `FC000001` | 表内唯一，创建后不修改 |
| `customer_name` | VARCHAR(128) | 否 | - | 客户名称 | `示例物流客户A` | 去除首尾空格后非空 |
| `customer_type` | VARCHAR(20) | 否 | - | 客户类型 | `ENTERPRISE` | `ENTERPRISE/INDIVIDUAL` |
| `industry` | VARCHAR(64) | 是 | - | 所属行业 | `MANUFACTURING` | 个人客户可为空 |
| `contact_name` | VARCHAR(64) | 否 | - | 联系人 | `张三` | 合成联系人，不使用真实姓名 |
| `contact_phone` | VARCHAR(32) | 否 | - | 联系手机（脱敏） | `138****0000` | 仅允许脱敏值，禁止明文 |
| `billing_address` | VARCHAR(255) | 是 | - | 账单地址 | `示例省示例市示例路1号` | 不得写入真实详细地址 |
| `credit_level` | VARCHAR(16) | 是 | - | 信用等级 | `A` | `A/B/C/D/UNRATED` |
| `status` | VARCHAR(16) | 否 | - | 客户状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 源记录创建时间 | `2026-01-02 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 源记录更新时间 | `2026-01-02 09:00:00` | 每次有效变更刷新 |

业务约束：存在历史订单的客户只能停用，不能物理删除。货运客户与客运乘客是不同实体，
不合并源表；各自映射到独立维度（见 6.6/6.7）。

### 4.2 `freight_order`

- 粒度：一行一次货运订单。
- 主键：`order_id`。自然键：`order_no`。
- 关系：属于一个客户与一个销售组织；引用起终城市；拥有多条明细；可拆分为多个运单；
  可关联多笔支付流水。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `order_id` | BIGINT | 否 | PK | 订单内部 ID | `20001` | 表内唯一 |
| `order_no` | VARCHAR(32) | 否 | UK | 订单编号 | `FO202601020001` | 表内唯一；建议包含日期与序列 |
| `customer_id` | BIGINT | 否 | FK | 下单客户 | `10001` | 引用 `freight_customer` |
| `sales_org_id` | BIGINT | 否 | FK | 销售/归属组织 | `30001` | 引用 `source_organization` |
| `order_date` | DATE | 否 | - | 业务下单日期 | `2026-01-02` | 用于业务日期口径 |
| `origin_city_id` | BIGINT | 否 | FK | 起始城市 | `310100` | 引用 `source_city` |
| `dest_city_id` | BIGINT | 否 | FK | 目的城市 | `320100` | 引用 `source_city`；与起点不同（CHECK） |
| `requested_pickup_time` | DATETIME | 否 | - | 客户要求提货时间 | `2026-01-03 08:00:00` | 与要求送达时间的先后由质量检查 |
| `requested_delivery_time` | DATETIME | 否 | - | 客户要求送达时间 | `2026-01-04 18:00:00` | 不早于要求的提货时间（CHECK） |
| `total_freight_amount` | DECIMAL(18,2) | 否 | - | 订单记录金额 | `1250.00` | `>= 0`（CHECK）；与明细汇总的差异受规则监控 |
| `currency` | CHAR(3) | 否 | - | 币种 | `CNY` | 本阶段固定 `CNY` |
| `order_status` | VARCHAR(20) | 否 | - | 订单状态 | `CONFIRMED` | 见订单状态机 |
| `cancel_reason` | VARCHAR(255) | 是 | - | 取消原因 | `客户计划调整` | `order_status=CANCELLED` 时不应为空（质量检查） |
| `cancelled_at` | DATETIME | 是 | - | 取消时间 | `2026-01-02 15:30:00` | 不早于 `created_at` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-02 10:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-02 10:30:00` | 状态变化时刷新 |

业务约束：一个订单可以有多个运单；订单取消时若存在执行中运单，必须先处理运单。

### 4.3 `freight_order_detail`

- 粒度：一行一个货运订单货物明细行。
- 主键：`order_detail_id`。
- 唯一键：UNIQUE (`order_id`, `line_no`)（组合唯一；`line_no` 不允许全局唯一）。
- 关系：多行属于一个 `freight_order`。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `order_detail_id` | BIGINT | 否 | PK | 明细内部 ID | `21001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 所属订单 | `20001` | 引用 `freight_order` |
| `line_no` | INT | 否 | NK | 订单内行号 | `1` | 参与组合唯一键 UNIQUE (`order_id`, `line_no`)；同一订单内唯一且 `> 0` |
| `cargo_name` | VARCHAR(128) | 否 | - | 货物名称 | `示例机械配件` | 非空 |
| `cargo_category` | VARCHAR(32) | 否 | - | 货物分类 | `GENERAL` | 受控枚举，Batch 1 固化 |
| `package_count` | INT | 否 | - | 件数 | `20` | `> 0`（CHECK） |
| `weight_kg` | DECIMAL(12,3) | 否 | - | 总重量（千克） | `1500.500` | `> 0`（CHECK） |
| `volume_m3` | DECIMAL(12,4) | 否 | - | 总体积（立方米） | `8.2500` | `>= 0`（CHECK） |
| `declared_value` | DECIMAL(18,2) | 是 | - | 申报价值 | `50000.00` | `>= 0`；空表示未申报 |
| `temperature_control` | TINYINT(1) | 否 | - | 是否温控 | `0` | 只能为 `0/1`（CHECK） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-02 10:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-02 10:00:00` | 每次更新刷新 |

业务约束：订单至少有一条明细；明细行号在订单内不重复，由组合唯一键强制。

### 4.4 `freight_waybill`

- 粒度：一行一个运单（实际承运执行单元）。
- 主键：`waybill_id`。自然键：`waybill_no`。
- 关系：属于一个订单；可关联多个轨迹、异常和支付；分配后引用车辆、司机、线路。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `waybill_id` | BIGINT | 否 | PK | 运单内部 ID | `22001` | 表内唯一 |
| `waybill_no` | VARCHAR(32) | 否 | UK | 运单编号 | `FW202601030001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 所属订单 | `20001` | 引用 `freight_order`；运单客户必须与订单客户一致（质量检查） |
| `vehicle_id` | BIGINT | 是 | FK | 承运车辆 | `40001` | 引用 `freight_vehicle`；`ASSIGNED` 及之后状态应非空（质量检查） |
| `driver_id` | BIGINT | 是 | FK | 承运司机 | `50001` | 引用 `freight_driver`；同上 |
| `route_id` | BIGINT | 是 | FK | 规划线路 | `60001` | 引用 `freight_route`；分配后应非空 |
| `origin_city_id` | BIGINT | 否 | FK | 运单起点城市 | `310100` | 引用 `source_city` |
| `dest_city_id` | BIGINT | 否 | FK | 运单终点城市 | `320100` | 引用 `source_city`；与起点不同（CHECK） |
| `planned_pickup_time` | DATETIME | 否 | - | 计划提货时间 | `2026-01-03 08:00:00` | 早于计划送达（CHECK） |
| `planned_delivery_time` | DATETIME | 否 | - | 计划送达时间 | `2026-01-04 18:00:00` | 晚于计划提货 |
| `actual_pickup_time` | DATETIME | 是 | - | 实际提货时间 | `2026-01-03 08:45:00` | `PICKED_UP` 及之后非空（质量检查） |
| `actual_delivery_time` | DATETIME | 是 | - | 实际签收/送达时间 | `2026-01-04 20:10:00` | `SIGNED` 时非空；可晚于计划 |
| `waybill_status` | VARCHAR(20) | 否 | - | 运单状态 | `IN_TRANSIT` | 见运单状态机 |
| `cancel_reason` | VARCHAR(255) | 是 | - | 取消原因 | `车辆调度调整` | `CANCELLED` 时非空（质量检查） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-02 11:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-03 08:45:00` | 状态变化时刷新 |

业务约束：同一订单可有多个运单；一个运单只能属于一个订单；同一车辆/司机在时间不重叠
的前提下可服务多个运单（应用事务 + 质量检查保障）。

### 4.5 `freight_vehicle`

- 粒度：一行一辆货运车辆。
- 主键：`vehicle_id`。自然键：`vehicle_no`、`plate_no`（均表内唯一）。
- 关系：可被多个运单在不同时间引用；归属一个运营组织；当前所在城市可空。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `vehicle_id` | BIGINT | 否 | PK | 车辆内部 ID | `40001` | 表内唯一 |
| `vehicle_no` | VARCHAR(32) | 否 | UK | 车辆业务编号 | `FV000001` | 表内唯一 |
| `plate_no` | VARCHAR(16) | 否 | UK | 车牌号（合成） | `沪A00001` | 表内唯一；不得使用真实车辆信息 |
| `vehicle_type` | VARCHAR(32) | 否 | - | 车型 | `BOX_TRUCK` | 受控枚举 |
| `load_capacity_kg` | DECIMAL(12,3) | 否 | - | 额定载重 | `10000.000` | `> 0`（CHECK） |
| `volume_capacity_m3` | DECIMAL(12,4) | 否 | - | 额定容积 | `45.0000` | `> 0`（CHECK） |
| `ownership_type` | VARCHAR(16) | 否 | - | 自有/外协 | `OWNED` | `OWNED/OUTSOURCED` |
| `operator_org_id` | BIGINT | 否 | FK | 运营组织 | `30001` | 引用 `source_organization` |
| `operation_status` | VARCHAR(20) | 否 | - | 运营状态 | `AVAILABLE` | `AVAILABLE/IN_USE/MAINTENANCE/RETIRED` |
| `current_city_id` | BIGINT | 是 | FK | 当前所在城市 | `310100` | 引用 `source_city`；未知时为空 |
| `registration_date` | DATE | 否 | - | 注册日期 | `2024-05-20` | 不晚于当前日期 |
| `insurance_expiry_date` | DATE | 是 | - | 保险到期日 | `2027-05-19` | 到期车辆仍保留历史 |
| `status` | VARCHAR(16) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-05-20 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 状态变化时刷新 |

业务约束：停用/退役车辆不得被新运单分配；历史运单仍可查询该车辆。

### 4.6 `freight_driver`

- 粒度：一行一名货运司机。
- 主键：`driver_id`。自然键：`driver_no`；驾驶证号哈希表内唯一。
- 关系：可被多个运单在不同时间引用；归属于组织。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `driver_id` | BIGINT | 否 | PK | 司机内部 ID | `50001` | 表内唯一 |
| `driver_no` | VARCHAR(32) | 否 | UK | 司机业务编号 | `FD000001` | 表内唯一 |
| `driver_name` | VARCHAR(64) | 否 | - | 姓名（合成） | `李四` | 不使用真实身份 |
| `gender` | CHAR(1) | 是 | - | 性别 | `M` | `M/F/U`，未知用 `U` |
| `phone` | VARCHAR(32) | 否 | - | 手机号（脱敏） | `139****0000` | 禁止明文 |
| `driver_license_no_hash` | CHAR(64) | 否 | UK | 驾驶证号哈希 | `a1b2...64位十六进制` | 不保存明文；表内唯一 |
| `driver_license_masked` | VARCHAR(32) | 是 | - | 驾驶证号脱敏展示 | `****0000` | 只能为脱敏值 |
| `license_type` | VARCHAR(16) | 否 | - | 准驾车型 | `A2` | 受控枚举 |
| `license_expiry_date` | DATE | 否 | - | 驾驶证到期日 | `2028-12-31` | 过期不得分配新任务 |
| `org_id` | BIGINT | 否 | FK | 所属组织 | `30001` | 引用 `source_organization` |
| `employment_status` | VARCHAR(20) | 否 | - | 任职状态 | `ACTIVE` | `ACTIVE/LEAVE/TERMINATED` |
| `hire_date` | DATE | 否 | - | 入职日期 | `2023-03-01` | 不晚于当前日期 |
| `status` | VARCHAR(16) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2023-03-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 状态变化时刷新 |

业务约束：停用/离职司机不得被新运单分配；证件信息仅保存哈希与脱敏值。

### 4.7 `freight_route`

- 粒度：一行一条货运线路主数据。
- 主键：`route_id`。自然键：`route_code`。
- 关系：可被多个运单引用；起终点城市必须有效且不同。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `route_id` | BIGINT | 否 | PK | 线路内部 ID | `60001` | 表内唯一 |
| `route_code` | VARCHAR(32) | 否 | UK | 线路编号 | `FR-SHA-NKG-01` | 表内唯一 |
| `origin_city_id` | BIGINT | 否 | FK | 起点城市 | `310100` | 引用 `source_city` |
| `dest_city_id` | BIGINT | 否 | FK | 终点城市 | `320100` | 引用 `source_city`；与起点不同（CHECK） |
| `distance_km` | DECIMAL(10,2) | 否 | - | 参考里程 | `312.50` | `> 0`（CHECK） |
| `estimated_hours` | DECIMAL(8,2) | 否 | - | 预计运输时长 | `5.50` | `> 0`（CHECK） |
| `route_type` | VARCHAR(20) | 否 | - | 线路类型 | `LINEHAUL` | `LINEHAUL/DISTRIBUTION` |
| `status` | VARCHAR(16) | 否 | - | 线路状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：停用线路不能用于新建运单，但历史运单仍可关联。

### 4.8 `freight_tracking`

- 粒度：一行一条运单轨迹事件。
- 主键：`tracking_id`。自然键：`event_id`（全局唯一，幂等键）。
- 关系：多条轨迹属于一个运单；事件可能重复、迟到、乱序。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `tracking_id` | BIGINT | 否 | PK | 轨迹记录内部 ID | `70001` | 表内唯一 |
| `event_id` | VARCHAR(64) | 否 | UK | 轨迹事件幂等 ID | `trk-20260103-0001` | 全局唯一；重复上报不得重复入库/计数 |
| `waybill_id` | BIGINT | 否 | FK | 所属运单 | `22001` | 引用 `freight_waybill` |
| `event_time` | DATETIME | 否 | - | 事件发生时间 | `2026-01-03 10:15:00` | 业务时间；用于排序/窗口 |
| `event_type` | VARCHAR(32) | 否 | - | 事件类型 | `IN_TRANSIT` | 受控枚举，如 `PICKUP/IN_TRANSIT/ARRIVE/SIGNED` |
| `city_id` | BIGINT | 是 | FK | 事件所在城市 | `330100` | 引用 `source_city`；可未知 |
| `longitude` | DECIMAL(10,6) | 是 | - | 经度 | `120.155100` | `[-180,180]`（CHECK）；与纬度成对为空/非空 |
| `latitude` | DECIMAL(10,6) | 是 | - | 纬度 | `30.274100` | `[-90,90]`（CHECK）；与经度成对 |
| `location_desc` | VARCHAR(255) | 是 | - | 位置描述 | `示例服务区` | 不写入真实地址 |
| `event_source` | VARCHAR(20) | 否 | - | 事件来源 | `DRIVER_APP` | `DRIVER_APP/DEVICE/API/MANUAL` |
| `received_at` | DATETIME | 否 | - | 服务端接收时间 | `2026-01-03 10:16:02` | 可晚于 `event_time`；用于时延分析 |
| `created_at` | DATETIME | 否 | - | 入库时间 | `2026-01-03 10:16:03` | 不得早于 `received_at` |

业务约束：`event_id` 唯一；事件时间不得晚于入库时间超过合理阈值（质量检查）。

### 4.9 `freight_payment`

- 粒度：一行一笔支付/退款/调整/冲正流水（一次支付尝试）。
- 主键：`payment_id`。自然键：`payment_no`（每次尝试独立编号）。
- 唯一键：UNIQUE (`payment_channel`, `channel_transaction_id`)（组合唯一；可空策略见下）。
- 关系：必须关联订单与客户；可选关联运单；`REVERSAL` 自引用被冲正流水。

流水类型与金额语义（详见 [business_requirements.md](business_requirements.md) 4.5）：

- `PAYMENT`：支付，成功后为现金流入；`amount` 为正数。
- `REFUND`：退款，成功后为现金流出；`amount` 为正数表示退款金额。
- `ADJUSTMENT`：调整，非现金或内部调整；`amount` 为正数。
- `REVERSAL`：冲正，必须引用被冲正的原流水；`amount` 为正数。
- 金额约定：`amount` 恒为正数（业务金额大小），资金方向由 `payment_type` 表达；
  净现金 = 成功 `PAYMENT` − 成功 `REFUND` − 成功 `REVERSAL`，在数仓计算，源库不存净额。
- 支付尝试语义：同一订单可多次支付尝试；每次尝试一条流水、独立 `payment_no`；
  失败尝试不进入任何现金口径，可共享同一订单号但拥有各自的流水编号。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `payment_id` | BIGINT | 否 | PK | 支付流水内部 ID | `80001` | 表内唯一 |
| `payment_no` | VARCHAR(32) | 否 | UK | 支付业务编号（每次尝试唯一） | `FP202601040001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 关联订单 | `20001` | 引用 `freight_order` |
| `waybill_id` | BIGINT | 是 | FK | 关联运单 | `22001` | 引用 `freight_waybill`；若填写必须属于同一订单（质量检查） |
| `customer_id` | BIGINT | 否 | FK | 付款客户 | `10001` | 引用 `freight_customer`；与订单客户一致（质量检查） |
| `payment_type` | VARCHAR(20) | 否 | - | 流水类型 | `PAYMENT` | `PAYMENT/REFUND/ADJUSTMENT/REVERSAL` |
| `reversal_of_payment_id` | BIGINT | 是 | FK | 被冲正的原流水 | 空 | 引用 `freight_payment`（自引用）；`REVERSAL` 时必填（CHECK）；不得指向自身 |
| `amount` | DECIMAL(18,2) | 否 | - | 流水金额（恒为正数） | `1250.00` | `> 0`（CHECK）；方向由 `payment_type` 表达 |
| `currency` | CHAR(3) | 否 | - | 币种 | `CNY` | 本阶段固定 `CNY` |
| `payment_status` | VARCHAR(20) | 否 | - | 支付状态 | `SUCCEEDED` | `INITIATED/SUCCEEDED/FAILED/REFUNDED/CLOSED` |
| `payment_channel` | VARCHAR(20) | 否 | - | 支付渠道 | `BANK_TRANSFER` | 受控枚举 |
| `channel_transaction_id` | VARCHAR(64) | 是 | NK | 渠道流水号（脱敏/占位） | `CH-TXN-000001` | 参与组合唯一键 UNIQUE (`payment_channel`, `channel_transaction_id`)；不得使用真实凭证 |
| `paid_at` | DATETIME | 是 | - | 支付成功时间 | `2026-01-04 09:30:00` | `SUCCEEDED` 时非空（CHECK） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-04 09:29:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-04 09:30:00` | 状态变化时刷新 |

业务约束：

- `SUCCEEDED` 且类型为 `PAYMENT/REFUND` 的流水必须有渠道流水号（CHECK + 质量检查）；
  `ADJUSTMENT` 或未完成尝试可无渠道流水号（NULL）。
- 可空唯一策略：组合唯一键中 `channel_transaction_id` 为 NULL 的行互不冲突（MySQL 8 行为），
  因此 NULL 行的去重依赖 `payment_no` 唯一与幂等提交控制；NULL 仅允许出现在
  非现金调整与未成功尝试中。
- 只将 `SUCCEEDED` 且未被冲正/全额退款的 `PAYMENT` 计入现金流入；失败尝试不计入。
- `REVERSAL` 不改写被冲正流水，只表达冲正关系；净现金口径在数仓计算。

### 4.10 `freight_exception`

- 粒度：一行一个运输异常事件。
- 主键：`exception_id`。自然键：`exception_no`。
- 关系：必须关联订单；可选关联运单；可关联处理组织。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `exception_id` | BIGINT | 否 | PK | 异常内部 ID | `90001` | 表内唯一 |
| `exception_no` | VARCHAR(32) | 否 | UK | 异常编号 | `FE202601040001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 关联订单 | `20001` | 引用 `freight_order` |
| `waybill_id` | BIGINT | 是 | FK | 关联运单 | `22001` | 引用 `freight_waybill`；若填写必须属于同一订单 |
| `exception_type` | VARCHAR(32) | 否 | - | 异常类型 | `DELAY` | `DELAY/DAMAGE/VEHICLE_FAILURE/ADDRESS/DELIVERY_DISPUTE/OTHER` |
| `exception_level` | VARCHAR(16) | 否 | - | 等级 | `HIGH` | `LOW/MEDIUM/HIGH/CRITICAL` |
| `occurred_at` | DATETIME | 否 | - | 实际发生时间 | `2026-01-03 14:00:00` | 不晚于上报时间（CHECK） |
| `reported_at` | DATETIME | 否 | - | 上报时间 | `2026-01-03 14:10:00` | 用于及时性指标 |
| `handling_org_id` | BIGINT | 是 | FK | 处理组织 | `30001` | 引用 `source_organization`；未指派时可空 |
| `handling_status` | VARCHAR(20) | 否 | - | 处理状态 | `HANDLING` | 见异常状态机 |
| `resolved_at` | DATETIME | 是 | - | 解决时间 | `2026-01-03 20:00:00` | 仅解决/关闭后填写；不早于发生时间（CHECK） |
| `description` | VARCHAR(500) | 否 | - | 异常描述 | `示例：道路管制导致延误` | 不得包含个人敏感信息 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-03 14:10:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-03 20:00:00` | 状态变化时刷新 |

业务约束：异常关闭不自动关闭运单。

## 5. 客运业务源表

### 5.1 `passenger_info`

- 粒度：一行一名乘客（自然人）。
- 主键：`passenger_id`。自然键：`passenger_no`；证件号哈希表内唯一。
- 隐私：只保存证件号/手机号的哈希和脱敏值，不保存明文。
- 实体边界：乘客是自然人，与货运客户（企业/个人货主）是不同实体；不合并源表，
  不共享同一张维表（见 6.6/6.7）。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_id` | BIGINT | 否 | PK | 乘客内部 ID | `110001` | 表内唯一 |
| `passenger_no` | VARCHAR(32) | 否 | UK | 乘客编号 | `P000001` | 表内唯一 |
| `passenger_name` | VARCHAR(64) | 否 | - | 姓名（合成） | `王五` | 不使用真实身份 |
| `gender` | CHAR(1) | 是 | - | 性别 | `F` | `M/F/U` |
| `birth_date` | DATE | 是 | - | 出生日期 | `1990-01-01` | 不晚于当前日期 |
| `id_type` | VARCHAR(16) | 否 | - | 证件类型 | `ID_CARD` | `ID_CARD/PASSPORT/OTHER` |
| `id_number_hash` | CHAR(64) | 否 | UK | 证件号哈希 | `c3d4...64位十六进制` | 不存明文；表内唯一 |
| `id_number_masked` | VARCHAR(32) | 否 | - | 证件号脱敏 | `****0000` | 仅脱敏值 |
| `phone_hash` | CHAR(64) | 是 | - | 手机号哈希 | `e5f6...64位十六进制` | 可用于匹配，不建唯一约束 |
| `phone_masked` | VARCHAR(32) | 是 | - | 手机号脱敏 | `137****0000` | 仅脱敏值 |
| `registration_channel` | VARCHAR(20) | 否 | - | 注册渠道 | `APP` | `APP/WEB/COUNTER/AGENT` |
| `registered_at` | DATETIME | 否 | - | 注册时间 | `2025-12-01 09:00:00` | 不晚于 `updated_at` |
| `status` | VARCHAR(16) | 否 | - | 乘客状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2025-12-01 09:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：手机号不作为唯一身份；一个自然人可能对应多个账号的治理问题在质量规则中识别。

### 5.2 `passenger_order`

- 粒度：一行一次乘客购票订单。
- 主键：`passenger_order_id`。自然键：`order_no`。
- 关系：属于一个乘客；包含多张车票；可关联多笔退票。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_order_id` | BIGINT | 否 | PK | 乘客订单内部 ID | `120001` | 表内唯一 |
| `order_no` | VARCHAR(32) | 否 | UK | 订单编号 | `PO202601050001` | 表内唯一 |
| `passenger_id` | BIGINT | 否 | FK | 购票乘客 | `110001` | 引用 `passenger_info` |
| `purchase_channel` | VARCHAR(20) | 否 | - | 购票渠道 | `APP` | `APP/WEB/COUNTER/AGENT` |
| `order_time` | DATETIME | 否 | - | 订单创建时间 | `2026-01-05 08:00:00` | 用于业务日期与漏斗 |
| `total_ticket_amount` | DECIMAL(18,2) | 否 | - | 票面总额 | `360.00` | `>= 0`（CHECK） |
| `discount_amount` | DECIMAL(18,2) | 否 | - | 优惠总额 | `20.00` | `>= 0` 且不超过票面总额（CHECK） |
| `payable_amount` | DECIMAL(18,2) | 否 | - | 应付金额 | `340.00` | 应等于票面减优惠；允许规则容差（质量检查） |
| `paid_amount` | DECIMAL(18,2) | 否 | - | 实付金额 | `340.00` | `>= 0`（CHECK）；与应付的差异受规则监控 |
| `order_status` | VARCHAR(20) | 否 | - | 订单状态 | `PAID` | 见乘客订单状态机 |
| `payment_status` | VARCHAR(20) | 否 | - | 支付状态 | `PAID` | `UNPAID/PAID/REFUNDING/PARTIALLY_REFUNDED/REFUNDED` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 08:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-05 08:01:00` | 状态变化时刷新 |

业务约束：支付前取消不产生退款；支付后退票需逐票处理；一个订单可包含多张车票。

### 5.3 `passenger_ticket`

- 粒度：一行一张车票。
- 主键：`ticket_id`。自然键：`ticket_no`。
- 关系：属于一个乘客订单和一个乘客；对应一个班次；可有多个检票尝试、退票申请和改签记录；
  座位占用由 `passenger_seat_allocation` 唯一性约束保证（本表不承担座位唯一性）。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `ticket_id` | BIGINT | 否 | PK | 车票内部 ID | `130001` | 表内唯一 |
| `ticket_no` | VARCHAR(32) | 否 | UK | 车票编号 | `PT202601050001` | 表内唯一 |
| `passenger_order_id` | BIGINT | 否 | FK | 所属订单 | `120001` | 引用 `passenger_order` |
| `passenger_id` | BIGINT | 否 | FK | 持票乘客 | `110001` | 引用 `passenger_info`；必须与订单乘客一致（质量检查） |
| `schedule_id` | BIGINT | 否 | FK | 所属班次 | `140001` | 引用 `passenger_schedule` |
| `origin_station_id` | BIGINT | 否 | FK | 上车站 | `150001` | 引用 `passenger_station`；应属于班次线路（质量检查） |
| `dest_station_id` | BIGINT | 否 | FK | 下车站 | `150003` | 引用 `passenger_station`；与上车站不同（CHECK） |
| `seat_no` | VARCHAR(16) | 是 | - | 座位号 | `08A` | 与班次车辆座位编号一致；唯一占用由 `passenger_seat_allocation` 保证 |
| `fare_amount` | DECIMAL(18,2) | 否 | - | 票面票价 | `120.00` | `>= 0`（CHECK） |
| `paid_share_amount` | DECIMAL(18,2) | 否 | - | 分摊后该票实付金额 | `114.00` | `>= 0`（CHECK）；无优惠时等于票价；分摊规则 Batch 1 固化 |
| `ticket_type` | VARCHAR(20) | 否 | - | 票种 | `ADULT` | `ADULT/CHILD/STUDENT/DISCOUNT` |
| `ticket_status` | VARCHAR(20) | 否 | - | 车票状态 | `ISSUED` | 见车票状态机与迁移矩阵 |
| `issued_at` | DATETIME | 否 | - | 出票时间 | `2026-01-05 08:01:00` | 不早于订单时间 |
| `checked_in_at` | DATETIME | 是 | - | 成功检票时间 | `2026-01-06 08:20:00` | `CHECKED_IN/USED` 时非空（CHECK） |
| `used_at` | DATETIME | 是 | - | 行程完成时间 | `2026-01-06 09:00:00` | 不早于检票时间 |
| `refunded_at` | DATETIME | 是 | - | 退票完成时间 | 空 | `REFUNDED` 时非空（CHECK） |
| `changed_from_ticket_id` | BIGINT | 是 | FK | 改签来源车票 | 空 | 引用 `passenger_ticket`（自引用）；不能等于自身（CHECK） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 08:01:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 09:00:00` | 状态变化时刷新 |

业务约束：车票可退票、改签，但不可同时进行（互斥由 `REFUND_PENDING`/`CHANGE_PENDING`
过渡态 + 应用校验保证）；原票与新票的改签链路需保留。

### 5.4 `passenger_schedule`

- 粒度：一行一个班次服务实例（特定线路、日期和时间）。
- 主键：`schedule_id`。自然键：`schedule_code`。
- 关系：属于一条线路，使用一辆车；拥有多个车票、检票记录与座位分配。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `schedule_id` | BIGINT | 否 | PK | 班次内部 ID | `140001` | 表内唯一 |
| `schedule_code` | VARCHAR(32) | 否 | UK | 班次编号 | `PS20260106-001` | 表内唯一，包含服务日期与序列 |
| `route_id` | BIGINT | 否 | FK | 所属线路 | `160001` | 引用 `passenger_route` |
| `vehicle_id` | BIGINT | 是 | FK | 执行车辆 | `170001` | 引用 `passenger_vehicle`；未分配可空；发车前应非空（质量检查） |
| `origin_station_id` | BIGINT | 否 | FK | 起点站 | `150001` | 引用 `passenger_station` |
| `dest_station_id` | BIGINT | 否 | FK | 终点站 | `150003` | 引用 `passenger_station`；与起点不同（CHECK） |
| `planned_departure_time` | DATETIME | 否 | - | 计划发车时间 | `2026-01-06 09:00:00` | 早于计划到达（CHECK） |
| `planned_arrival_time` | DATETIME | 否 | - | 计划到达时间 | `2026-01-06 13:30:00` | 晚于计划发车 |
| `actual_departure_time` | DATETIME | 是 | - | 实际发车时间 | `2026-01-06 09:25:00` | 延误场景可晚于计划 |
| `actual_arrival_time` | DATETIME | 是 | - | 实际到达时间 | `2026-01-06 13:50:00` | 不早于实际发车（CHECK） |
| `planned_capacity` | INT | 否 | - | 计划座位数 | `45` | `> 0`（CHECK）；不得超过执行车辆座位数（质量检查） |
| `service_status` | VARCHAR(20) | 否 | - | 班次状态 | `SCHEDULED` | 见班次状态机 |
| `delay_minutes` | INT | 否 | - | 延误分钟数 | `25` | `>= 0`（CHECK）；无延误为 0 |
| `cancellation_reason` | VARCHAR(255) | 是 | - | 取消原因 | 空 | `CANCELLED` 时非空（质量检查） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-01 10:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 13:50:00` | 状态变化时刷新 |

业务约束：班次取消不删除；计划容量受执行车辆座位数约束；车辆变更仅保留当前车辆字段，
完整分配历史是否需要单独表在 Batch 1 评审（见第 8 章待细化事项）。

### 5.5 `passenger_route`

- 粒度：一行一条客运线路。
- 主键：`route_id`。自然键：`route_code`。
- 关系：拥有多个班次；连接起点城市和终点城市。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `route_id` | BIGINT | 否 | PK | 线路内部 ID | `160001` | 表内唯一 |
| `route_code` | VARCHAR(32) | 否 | UK | 线路编号 | `PR-SHA-NKG-01` | 表内唯一 |
| `route_name` | VARCHAR(128) | 否 | - | 线路名称 | `上海—南京示例线` | 非空 |
| `origin_city_id` | BIGINT | 否 | FK | 起点城市 | `310100` | 引用 `source_city` |
| `dest_city_id` | BIGINT | 否 | FK | 终点城市 | `320100` | 引用 `source_city`；与起点不同（CHECK） |
| `distance_km` | DECIMAL(10,2) | 否 | - | 参考里程 | `301.00` | `> 0`（CHECK） |
| `duration_minutes` | INT | 否 | - | 计划时长 | `270` | `> 0`（CHECK） |
| `route_type` | VARCHAR(20) | 否 | - | 线路类型 | `INTERCITY` | `INTERCITY/CITY/TOURIST` |
| `status` | VARCHAR(16) | 否 | - | 线路状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：停用线路不再生成新班次，历史班次保持可查询。

### 5.6 `passenger_station`

- 粒度：一行一个客运站点。
- 主键：`station_id`。自然键：`station_code`。
- 关系：被班次、车票和检票记录引用；属于城市。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `station_id` | BIGINT | 否 | PK | 站点内部 ID | `150001` | 表内唯一 |
| `station_code` | VARCHAR(32) | 否 | UK | 站点编号 | `ST-SHA-01` | 表内唯一 |
| `station_name` | VARCHAR(128) | 否 | - | 站点名称 | `示例上海站` | 合成名称 |
| `city_id` | BIGINT | 否 | FK | 所属城市 | `310100` | 引用 `source_city` |
| `station_type` | VARCHAR(20) | 否 | - | 站点类型 | `TERMINAL` | `TERMINAL/INTERMEDIATE` |
| `address` | VARCHAR(255) | 是 | - | 地址 | `示例市示例区示例路1号` | 合成地址 |
| `longitude` | DECIMAL(10,6) | 是 | - | 经度 | `121.473700` | `[-180,180]`（CHECK） |
| `latitude` | DECIMAL(10,6) | 是 | - | 纬度 | `31.230400` | `[-90,90]`（CHECK） |
| `operation_status` | VARCHAR(20) | 否 | - | 运营状态 | `OPEN` | `OPEN/CLOSED/MAINTENANCE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：关闭站点不应生成新班次，历史班次和车票仍可关联。

### 5.7 `passenger_checkin`

- 粒度：一行一次检票尝试。
- 主键：`checkin_id`。自然键：`checkin_no`（幂等键）。
- 唯一约束：同一车票至多一次成功检票，由生成列 `successful_checkin_key` 的唯一索引强制。
- 关系：属于一个车票、乘客和班次。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `checkin_id` | BIGINT | 否 | PK | 检票记录内部 ID | `180001` | 表内唯一 |
| `checkin_no` | VARCHAR(32) | 否 | UK | 检票业务编号 | `CI202601060001` | 表内唯一，支持幂等 |
| `ticket_id` | BIGINT | 否 | FK | 被检车票 | `130001` | 引用 `passenger_ticket` |
| `passenger_id` | BIGINT | 否 | FK | 乘客 | `110001` | 引用 `passenger_info`；必须与车票一致（质量检查） |
| `schedule_id` | BIGINT | 否 | FK | 班次 | `140001` | 引用 `passenger_schedule`；必须与车票班次一致（质量检查） |
| `station_id` | BIGINT | 否 | FK | 检票站点 | `150001` | 引用 `passenger_station`；应为车票上车站（质量检查） |
| `checkin_time` | DATETIME | 否 | - | 检票尝试时间 | `2026-01-06 08:20:00` | 不得超过合理时间窗（业务规则） |
| `checkin_channel` | VARCHAR(20) | 否 | - | 检票渠道 | `GATE_SCAN` | `GATE_SCAN/MOBILE/MANUAL` |
| `gate_no` | VARCHAR(16) | 是 | - | 闸机编号 | `G03` | 人工检票可空 |
| `checkin_status` | VARCHAR(16) | 否 | - | 检票结果 | `SUCCESS` | `SUCCESS/FAILED/REVOKED` |
| `successful_checkin_key` | BIGINT | 是 | GK | 成功检票键（生成列） | `130001` | `GENERATED ALWAYS AS (CASE WHEN checkin_status='SUCCESS' THEN ticket_id ELSE NULL END)`；UNIQUE 索引：每票至多一次成功 |
| `failure_reason` | VARCHAR(128) | 是 | - | 失败原因 | 空 | `FAILED` 时非空（质量检查） |
| `created_at` | DATETIME | 否 | - | 入库时间 | `2026-01-06 08:20:01` | 不早于检票时间 |

业务约束：重复成功请求按 `checkin_no` 幂等；即使绕过幂等，`successful_checkin_key`
唯一索引也在数据库层拒绝第二张成功记录；`REVOKED` 保留审计。

### 5.8 `passenger_refund`

- 粒度：一行一次退票申请/处理记录。
- 主键：`refund_id`。自然键：`refund_no`。
- 唯一键：UNIQUE (`refund_channel`, `channel_refund_id`)（组合唯一；可空策略见下）；
  同一车票至多一次成功退款由生成列 `successful_refund_key` 强制。
- 金额语义：`refund_amount` = 实际退给乘客的净额；`fee_amount` = 退票手续费；
  `refund_amount + fee_amount` 构成从票款中扣减的总额。
- 退款模式（项目假设）：**每张车票至多一次成功退款（全额退款）**，不支持多次部分退款；
  失败/取消的申请保留并可重试。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `refund_id` | BIGINT | 否 | PK | 退票记录内部 ID | `190001` | 表内唯一 |
| `refund_no` | VARCHAR(32) | 否 | UK | 退票业务编号 | `RF202601060001` | 表内唯一 |
| `ticket_id` | BIGINT | 否 | FK | 原车票 | `130001` | 引用 `passenger_ticket` |
| `passenger_order_id` | BIGINT | 否 | FK | 所属订单 | `120001` | 引用 `passenger_order`；必须与车票订单一致（质量检查） |
| `request_time` | DATETIME | 否 | - | 申请时间 | `2026-01-05 20:00:00` | 不早于出票时间 |
| `refund_amount` | DECIMAL(18,2) | 否 | - | 退款净额（退给乘客） | `96.00` | `>= 0`（CHECK）；`refund_amount + fee_amount <= 票实付分摊金额`（质量检查；Batch 1 固化分摊规则） |
| `fee_amount` | DECIMAL(18,2) | 否 | - | 退票手续费 | `24.00` | `>= 0`（CHECK） |
| `refund_reason` | VARCHAR(128) | 否 | - | 退票原因 | `行程变更` | 受控枚举或自由文本 |
| `refund_status` | VARCHAR(20) | 否 | - | 退款状态 | `SUCCEEDED` | `REQUESTED/APPROVED/REJECTED/PROCESSING/SUCCEEDED/CANCELLED` |
| `successful_refund_key` | BIGINT | 是 | GK | 成功退款键（生成列） | `130001` | `GENERATED ALWAYS AS (CASE WHEN refund_status='SUCCEEDED' THEN ticket_id ELSE NULL END)`；UNIQUE 索引：每票至多一次成功退款 |
| `refund_channel` | VARCHAR(20) | 是 | - | 退款渠道 | `ORIGINAL` | 原路退回/人工等 |
| `channel_refund_id` | VARCHAR(64) | 是 | NK | 渠道退款流水（脱敏） | `RF-CH-000001` | 参与组合唯一键 UNIQUE (`refund_channel`, `channel_refund_id`)；不得使用真实支付凭证 |
| `completed_at` | DATETIME | 是 | - | 退款完成时间 | `2026-01-06 10:00:00` | `SUCCEEDED` 时非空（CHECK） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 20:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 10:00:00` | 状态变化时刷新 |

业务约束：

- 可空唯一策略：`channel_refund_id` 为 NULL 仅允许出现在失败/取消尝试中；
  成功退款必须有渠道退款号（质量检查）。NULL 行互不冲突（MySQL 8 行为），
  业务幂等依赖 `refund_no` 唯一与提交控制。
- 失败/被拒申请不改变车票状态；只有 `SUCCEEDED` 触发车票 `REFUNDED` 与座位释放。
- 每次退款必须引用原车票；退票金额不得超过该票实付分摊金额。

### 5.9 `passenger_change`

- 粒度：一行一次改签记录。
- 主键：`change_id`。自然键：`change_no`。
- 关系：链接原车票与新票；可多次形成改签链。
- 差额语义：`fare_difference` 为带符号差额 = 新票价 − 原票价；**正值**表示乘客补款，
  **负值**表示向乘客退款；改签手续费 `fee_amount` 单独记录，不并入差额。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `change_id` | BIGINT | 否 | PK | 改签记录内部 ID | `200001` | 表内唯一 |
| `change_no` | VARCHAR(32) | 否 | UK | 改签业务编号 | `CH202601060001` | 表内唯一 |
| `original_ticket_id` | BIGINT | 否 | FK | 原车票 | `130001` | 引用 `passenger_ticket` |
| `new_ticket_id` | BIGINT | 是 | FK | 新车票 | `130002` | 引用 `passenger_ticket`；`COMPLETED` 时非空（CHECK）；不能等于原票（CHECK） |
| `passenger_id` | BIGINT | 否 | FK | 乘客 | `110001` | 引用 `passenger_info`；与原票乘客一致（质量检查） |
| `request_time` | DATETIME | 否 | - | 改签申请时间 | `2026-01-05 20:30:00` | 不早于原票出票 |
| `fee_amount` | DECIMAL(18,2) | 否 | - | 改签手续费 | `10.00` | `>= 0`（CHECK） |
| `fare_difference` | DECIMAL(18,2) | 否 | - | 票款差额（带符号） | `30.00` | 正值 = 乘客补款；负值 = 向乘客退款；不得与手续费混计 |
| `change_reason` | VARCHAR(128) | 否 | - | 改签原因 | `时间调整` | 受控枚举或自由文本 |
| `change_status` | VARCHAR(20) | 否 | - | 改签状态 | `COMPLETED` | `REQUESTED/APPROVED/REJECTED/COMPLETED/CANCELLED` |
| `completed_at` | DATETIME | 是 | - | 完成时间 | `2026-01-05 20:35:00` | `COMPLETED` 时非空（CHECK） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 20:30:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-05 20:35:00` | 状态变化时刷新 |

业务约束：同一原票不得同时完成退票和改签（过渡态互斥 + 应用校验）；
改签链中一张票最多有一个直接新车票；失败改签不改变原票有效性；
补款/退款通过原订单渠道完成并在改签记录留痕（承载方式见第 8 章待细化事项）。

### 5.10 `passenger_vehicle`

- 粒度：一行一辆客运车辆。
- 主键：`passenger_vehicle_id`。自然键：`vehicle_no`、`plate_no`（均表内唯一）。
- 关系：可服务多个班次；归属运营组织；当前站点可空。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_vehicle_id` | BIGINT | 否 | PK | 客运车辆内部 ID | `170001` | 表内唯一 |
| `vehicle_no` | VARCHAR(32) | 否 | UK | 车辆业务编号 | `PV000001` | 表内唯一 |
| `plate_no` | VARCHAR(16) | 否 | UK | 车牌号（合成） | `苏A00001` | 表内唯一 |
| `vehicle_type` | VARCHAR(32) | 否 | - | 车型 | `COACH` | 受控枚举 |
| `seat_count` | INT | 否 | - | 座位数 | `45` | `> 0`（CHECK） |
| `operator_org_id` | BIGINT | 否 | FK | 运营组织 | `30001` | 引用 `source_organization` |
| `current_station_id` | BIGINT | 是 | FK | 当前站点 | `150001` | 引用 `passenger_station`；未知时为空 |
| `operation_status` | VARCHAR(20) | 否 | - | 运营状态 | `AVAILABLE` | `AVAILABLE/IN_SERVICE/MAINTENANCE/RETIRED` |
| `manufacture_date` | DATE | 是 | - | 生产日期 | `2023-06-01` | 不晚于当前日期 |
| `status` | VARCHAR(16) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2023-06-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 每次变更刷新 |

业务约束：停用车辆不得被新班次分配；历史班次保持关联。

### 5.11 `passenger_seat_allocation`

- 粒度：一行一次座位分配生命周期（一个班次内一个座位被一张车票占用的一次过程）。
- 主键：`allocation_id`。
- 唯一约束：同一 `(schedule_id, seat_no)` 至多一条 `ACTIVE` 分配，由生成列
  `active_seat_key` 的唯一索引强制。MySQL 8 没有部分唯一索引，因此使用
  “状态条件生成列 + 唯一索引”实现条件唯一。
- 关系：属于一个班次，指向一张车票；退票/改签/取消释放分配，不删除历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `allocation_id` | BIGINT | 否 | PK | 分配记录内部 ID | `210001` | 表内唯一 |
| `schedule_id` | BIGINT | 否 | FK | 班次 | `140001` | 引用 `passenger_schedule` |
| `seat_no` | VARCHAR(16) | 否 | - | 座位号 | `08A` | 与班次执行车辆座位编号一致（质量检查） |
| `ticket_id` | BIGINT | 否 | FK | 占用该车票 | `130001` | 引用 `passenger_ticket`；车票班次必须与本分配班次一致（质量检查） |
| `allocation_status` | VARCHAR(20) | 否 | - | 分配状态 | `ACTIVE` | `ACTIVE/RELEASED` |
| `active_seat_key` | VARCHAR(64) | 是 | GK | 活跃座位键（生成列） | `140001:08A` | `GENERATED ALWAYS AS (CASE WHEN allocation_status='ACTIVE' THEN CONCAT(schedule_id, ':', seat_no) ELSE NULL END)`；UNIQUE 索引：同班次同座位至多一条 ACTIVE |
| `allocated_at` | DATETIME | 否 | - | 占用时间 | `2026-01-05 08:01:00` | 不早于车票出票时间 |
| `released_at` | DATETIME | 是 | - | 释放时间 | 空 | `ACTIVE` 时为空；`RELEASED` 时非空且不早于 `allocated_at`（CHECK） |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 08:01:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 10:00:00` | 状态变化时刷新 |

业务约束：

- 状态一致性：`(ACTIVE, released_at IS NULL)` 或 `(RELEASED, released_at IS NOT NULL)`
  二者必居其一（CHECK）。
- 历史保留：释放是状态变更（`RELEASED` + `released_at`），不物理删除；
  同一座位可被再次分配（新分配行）。
- 释放触发：车票进入 `REFUNDED`、`CHANGED`、`CANCELLED`、`EXPIRED` 时必须释放；
  `REFUND_PENDING`/`CHANGE_PENDING` 期间座位保持占用。
- 事务流程（见 7.4）：分配与车票创建在同一事务中提交或回滚。

## 6. 统一维度表（仓库层）

维度表属于数仓，不属于源库。由 ETL 从源主数据/源表独立构建、去重、映射并维护 SCD 历史；
源库不感知这些表，也不引用它们。

### 6.0 源到维度映射与键语义

**映射关系**（Batch 2 落地为 ODS 外部表后构建）：

| 源实体 | ODS 计划表 | 仓库维度 | 说明 |
| --- | --- | --- | --- |
| `source_city` | `ods_source_city_df` | `dim_city` | `city_code` 为自然键 |
| `source_organization` | `ods_source_organization_df` | `dim_organization` | `org_code` 为自然键 |
| `freight_customer` | `ods_freight_customer_df` | `dim_freight_customer` | 货运客户（企业/个人） |
| `passenger_info` | `ods_passenger_info_df` | `dim_passenger` | 乘客（自然人）；仅脱敏属性 |
| 客运/货运站点 | `ods_passenger_station_df` 等 | `dim_station` | `(source_domain, station_code)` |
| 货运/客运线路 | `ods_freight_route_df` 等 | `dim_route` | `(source_domain, route_code)` |
| 货运/客运车辆 | `ods_freight_vehicle_df` 等 | `dim_vehicle` | `(source_domain, vehicle_code)` |
| `freight_driver` | `ods_freight_driver_df` | `dim_driver` | `driver_no` |
| 日历（ETL 生成） | - | `dim_date` | Type 0 静态维度 |

**键语义**：

- 源 ID（`*_id`）是操作型标识，服务于源库事务与追溯；
- 仓库代理键（`*_key`）是分析型标识，由数仓 ETL 稳定分配；
- 两者取值不同，不得假设相等；ODS 保留源 ID 用于追溯，DWD 及以上只保存代理键；
- 维度表由仓库 ETL 独立维护，源库变更不会自动同步到维度。

**SCD 约定**：维度版本采用半开区间 `[effective_from, effective_to)`；当前版本
`effective_to` 为 `NULL`；每个自然键至多一个 `is_current = 1` 版本。详见
[warehouse_design.md](warehouse_design.md) 第 7 章。

### 6.1 `dim_date`

- 粒度：一行一个日历日期。
- 主键：`date_key`（`yyyyMMdd` 整数）。自然键：`full_date`（表内唯一，Type 0 静态维度）。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `date_key` | INT | 否 | PK | 日期代理键 | `20260106` | 与 `full_date` 一致 |
| `full_date` | DATE | 否 | UK | 完整日期 | `2026-01-06` | 唯一，覆盖分析范围 |
| `year` | SMALLINT | 否 | - | 年 | `2026` | 四位年份 |
| `quarter` | TINYINT | 否 | - | 季度 | `1` | `1-4` |
| `month` | TINYINT | 否 | - | 月 | `1` | `1-12` |
| `day` | TINYINT | 否 | - | 日 | `6` | `1-31` |
| `week_of_year` | TINYINT | 否 | - | ISO 周序号 | `2` | `1-53` |
| `day_of_week` | TINYINT | 否 | - | 周几 | `2` | `1=Monday ... 7=Sunday` |
| `day_name` | VARCHAR(16) | 否 | - | 星期名称 | `Tuesday` | 与 `day_of_week` 一致 |
| `is_weekend` | TINYINT(1) | 否 | - | 是否周末 | `0` | `0/1` |
| `is_holiday` | TINYINT(1) | 否 | - | 是否法定节假日 | `0` | `0/1`，来源规则版本化 |
| `holiday_name` | VARCHAR(64) | 是 | - | 节假日名称 | 空 | `is_holiday=1` 时非空 |
| `created_at` | DATETIME | 否 | - | 生成时间 | `2025-12-01 00:00:00` | 维度生成审计（静态维度仅此一项） |

### 6.2 `dim_city`

- 粒度：一行一个城市在某个 SCD2 版本下的属性快照。
- 主键：`city_key`。自然键：`city_code`；唯一约束为 `(city_code, effective_from)`，
  每个自然键最多一个当前版本。
- 来源：`source_city`（见 6.0 映射）。
- SCD：Type 2，城市等级、所属区域等变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `city_key` | BIGINT | 否 | PK | 城市代理键 | `1001` | 每个版本唯一 |
| `source_city_id` | BIGINT | 否 | - | 源城市 ID（`source_city.city_id`） | `310100` | 保留源标识用于追溯，不作为代理键 |
| `city_code` | VARCHAR(32) | 否 | NK | 城市业务编号 | `CITY-SHA` | 与版本生效时间组合唯一 |
| `city_name` | VARCHAR(64) | 否 | - | 城市名称 | `上海` | 非空 |
| `province_code` | VARCHAR(16) | 否 | - | 省级编号 | `31` | 受控地区编码 |
| `province_name` | VARCHAR(64) | 否 | - | 省级名称 | `上海` | 非空 |
| `region` | VARCHAR(32) | 否 | - | 大区 | `EAST` | `EAST/NORTH/SOUTH/CENTRAL/SOUTHWEST/NORTHWEST/NORTHEAST` |
| `city_tier` | SMALLINT | 是 | - | 城市等级 | `1` | `1-5` 或空；规则版本化 |
| `longitude` | DECIMAL(10,6) | 是 | - | 城市中心经度 | `121.473700` | `[-180,180]` |
| `latitude` | DECIMAL(10,6) | 是 | - | 城市中心纬度 | `31.230400` | `[-90,90]` |
| `status` | VARCHAR(16) | 否 | - | 城市状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 版本生效时间 | `2026-01-01 00:00:00` | 半开区间起点；同一自然键版本不重叠 |
| `effective_to` | DATETIME | 是 | - | 版本失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计；与有效性区间无关 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

### 6.3 `dim_station`

- 粒度：一行一个站点/货运场站在某个 SCD2 版本下的属性快照。
- 主键：`station_key`。自然键：`(source_domain, station_code)`；唯一约束包含
  `effective_from`，每个自然键最多一个当前版本。
- SCD：Type 2，站点名称、类型、运营状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `station_key` | BIGINT | 否 | PK | 站点代理键 | `2001` | 每个版本唯一 |
| `station_id` | BIGINT | 否 | - | 源站点 ID | `150001` | 与来源域配合 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `PASSENGER` | `PASSENGER/FREIGHT` |
| `station_code` | VARCHAR(32) | 否 | NK | 站点业务编号 | `ST-SHA-01` | 与来源域、版本生效时间组合唯一 |
| `station_name` | VARCHAR(128) | 否 | - | 站点名称 | `示例上海站` | 非空 |
| `city_key` | BIGINT | 否 | FK | 所属城市代理键 | `1001` | 引用 `dim_city` |
| `station_type` | VARCHAR(20) | 否 | - | 站点类型 | `TERMINAL` | `TERMINAL/INTERMEDIATE/FREIGHT_HUB` |
| `address` | VARCHAR(255) | 是 | - | 地址 | `示例市示例区示例路1号` | 合成地址 |
| `longitude` | DECIMAL(10,6) | 是 | - | 经度 | `121.473700` | 范围合法 |
| `latitude` | DECIMAL(10,6) | 是 | - | 纬度 | `31.230400` | 范围合法 |
| `status` | VARCHAR(16) | 否 | - | 当前业务状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

### 6.4 `dim_route`

- 粒度：一行一条货运/客运线路在某个 SCD2 版本下的属性快照。
- 主键：`route_key`。自然键：`(source_domain, route_code)`；唯一约束包含
  `effective_from`，每个自然键最多一个当前版本。
- SCD：Type 2，里程、计划时长、状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `route_key` | BIGINT | 否 | PK | 线路代理键 | `3001` | 每个版本唯一 |
| `route_id` | BIGINT | 否 | - | 源线路 ID | `60001` | 与来源域配合 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `FREIGHT` | `FREIGHT/PASSENGER` |
| `route_code` | VARCHAR(32) | 否 | NK | 线路业务编号 | `FR-SHA-NKG-01` | 与来源域、版本生效时间组合唯一 |
| `route_name` | VARCHAR(128) | 是 | - | 线路名称 | `上海—南京示例线` | 货运线路可为空 |
| `transport_mode` | VARCHAR(16) | 否 | - | 运输方式 | `FREIGHT` | `FREIGHT/PASSENGER`，与来源域一致 |
| `origin_city_key` | BIGINT | 否 | FK | 起点城市代理键 | `1001` | 引用 `dim_city` |
| `dest_city_key` | BIGINT | 否 | FK | 终点城市代理键 | `1002` | 与起点不同 |
| `distance_km` | DECIMAL(10,2) | 否 | - | 参考里程 | `301.00` | `> 0` |
| `status` | VARCHAR(16) | 否 | - | 线路状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

### 6.5 `dim_vehicle`

- 粒度：一行一辆货运或客运车辆在某个 SCD2 版本下的属性快照。
- 主键：`vehicle_key`。自然键：`(source_domain, vehicle_code)`；唯一约束包含
  `effective_from`，每个自然键最多一个当前版本。
- SCD：Type 2，车型、载重/座位数、运营组织、状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `vehicle_key` | BIGINT | 否 | PK | 车辆代理键 | `4001` | 每个版本唯一 |
| `vehicle_id` | BIGINT | 否 | - | 源车辆 ID | `170001` | 与来源域配合 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `PASSENGER` | `FREIGHT/PASSENGER` |
| `vehicle_code` | VARCHAR(32) | 否 | NK | 车辆业务编号 | `PV000001` | 与来源域、版本生效时间组合唯一 |
| `plate_no` | VARCHAR(16) | 否 | NK | 车牌号 | `苏A00001` | 与来源域、版本生效时间组合唯一；合成值 |
| `transport_mode` | VARCHAR(16) | 否 | - | 运输方式 | `PASSENGER` | `FREIGHT/PASSENGER` |
| `vehicle_type` | VARCHAR(32) | 否 | - | 车型 | `COACH` | 受控枚举 |
| `seat_count` | INT | 是 | - | 座位数 | `45` | 客运 `> 0`；货运可为空 |
| `load_capacity_kg` | DECIMAL(12,3) | 是 | - | 额定载重 | 空 | 货运 `> 0`；客运可为空 |
| `volume_capacity_m3` | DECIMAL(12,4) | 是 | - | 额定容积 | 空 | 货运 `> 0`，客运可空 |
| `operator_org_id` | BIGINT | 否 | - | 源运营组织 ID | `30001` | 保留源标识；分析时经 `dim_organization` 关联 |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

### 6.6 `dim_freight_customer`

- 粒度：一行一个货运客户在某个 SCD2 版本下的属性快照。
- 主键：`freight_customer_key`。自然键：`customer_code`；唯一约束包含
  `effective_from`，每个自然键最多一个当前版本。
- 来源：`freight_customer`。货运客户可以是企业或个人，但都是“货主”主体。
- SCD：Type 2，名称、类型、信用、状态变化保留历史。
- 决策：与乘客维度分离；共享主体（party）维度仅在出现明确跨域业务需求时再评估。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `freight_customer_key` | BIGINT | 否 | PK | 货运客户代理键 | `5001` | 每个版本唯一 |
| `source_customer_id` | BIGINT | 否 | - | 源客户 ID（`freight_customer.customer_id`） | `10001` | 保留源标识用于追溯 |
| `customer_code` | VARCHAR(32) | 否 | NK | 客户业务编号 | `FC000001` | 与版本生效时间组合唯一 |
| `customer_name` | VARCHAR(128) | 否 | - | 客户名称 | `示例物流客户A` | 合成名称 |
| `customer_type` | VARCHAR(20) | 否 | - | 客户类型 | `ENTERPRISE` | `ENTERPRISE/INDIVIDUAL` |
| `industry` | VARCHAR(64) | 是 | - | 行业 | `MANUFACTURING` | 个人客户可为空 |
| `city_key` | BIGINT | 是 | FK | 所在城市代理键 | `1001` | 引用 `dim_city` |
| `credit_level` | VARCHAR(16) | 是 | - | 信用等级 | `A` | `A/B/C/D/UNRATED` |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

隐私约束：联系人姓名/脱敏手机不进入该维度；联系方式展示归源库与受控报表范围。

### 6.7 `dim_passenger`

- 粒度：一行一名乘客在某个 SCD2 版本下的属性快照。
- 主键：`passenger_key`。自然键：`passenger_no`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- 来源：`passenger_info`。乘客是自然人；与货运客户维度分离。
- SCD：Type 2，脱敏姓名、注册渠道、状态变化保留历史。
- 隐私：证件哈希与手机哈希保留在源库/ODS 用于身份匹配；本维度只携带脱敏展示属性，
  不携带任何哈希或明文。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_key` | BIGINT | 否 | PK | 乘客代理键 | `7001` | 每个版本唯一 |
| `source_passenger_id` | BIGINT | 否 | - | 源乘客 ID（`passenger_info.passenger_id`） | `110001` | 保留源标识用于追溯 |
| `passenger_no` | VARCHAR(32) | 否 | NK | 乘客编号 | `P000001` | 与版本生效时间组合唯一 |
| `passenger_name_masked` | VARCHAR(64) | 否 | - | 脱敏姓名 | `王*` | 不保存明文姓名 |
| `gender` | CHAR(1) | 是 | - | 性别 | `F` | `M/F/U` |
| `birth_date` | DATE | 是 | - | 出生日期（合成） | `1990-01-01` | 分析用年龄段派生自该字段 |
| `id_type` | VARCHAR(16) | 是 | - | 证件类型 | `ID_CARD` | `ID_CARD/PASSPORT/OTHER` |
| `id_number_masked` | VARCHAR(32) | 是 | - | 证件号脱敏 | `****0000` | 仅脱敏值 |
| `registration_channel` | VARCHAR(20) | 是 | - | 注册渠道 | `APP` | `APP/WEB/COUNTER/AGENT` |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

### 6.8 `dim_organization`

- 粒度：一行一个组织在某个 SCD2 版本下的属性快照。
- 主键：`org_key`。自然键：`org_code`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- 来源：`source_organization`。组织包括总部、销售、运营、财务、站点等；货运和客运共用。
- SCD：Type 2，名称、层级、区域和状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `org_key` | BIGINT | 否 | PK | 组织代理键 | `6001` | 每个版本唯一 |
| `source_organization_id` | BIGINT | 否 | - | 源组织 ID（`source_organization.organization_id`） | `30001` | 保留源标识用于追溯 |
| `org_code` | VARCHAR(32) | 否 | NK | 组织业务编号 | `ORG-SHA-OPS` | 与版本生效时间组合唯一 |
| `org_name` | VARCHAR(128) | 否 | - | 组织名称 | `示例华东运营部` | 合成名称 |
| `org_type` | VARCHAR(24) | 否 | - | 组织类型 | `OPERATIONS` | `SALES/OPERATIONS/FINANCE/STATION/HEADQUARTERS` |
| `parent_org_key` | BIGINT | 是 | FK | 上级组织代理键 | `6000` | 引用 `dim_organization`（自引用）；根组织为空 |
| `region` | VARCHAR(32) | 是 | - | 所属区域 | `EAST` | 与城市区域体系一致 |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

### 6.9 `dim_driver`

- 粒度：一行一名司机在某个 SCD2 版本下的属性快照。
- 主键：`driver_key`。自然键：`driver_no`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- 来源：`freight_driver`。
- SCD：Type 2，准驾车型、组织、任职/状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `driver_key` | BIGINT | 否 | PK | 司机代理键 | `7001` | 每个版本唯一 |
| `source_driver_id` | BIGINT | 否 | - | 源司机 ID（`freight_driver.driver_id`） | `50001` | 保留源标识用于追溯 |
| `driver_no` | VARCHAR(32) | 否 | NK | 司机业务编号 | `FD000001` | 与版本生效时间组合唯一 |
| `driver_name` | VARCHAR(64) | 否 | - | 姓名（脱敏/合成） | `李*` | 不写入真实身份 |
| `license_type` | VARCHAR(16) | 否 | - | 准驾车型 | `A2` | 受控枚举 |
| `org_id` | BIGINT | 否 | - | 源所属组织 ID | `30001` | 保留源标识；分析时经 `dim_organization` 关联 |
| `employment_status` | VARCHAR(20) | 否 | - | 任职状态 | `ACTIVE` | `ACTIVE/LEAVE/TERMINATED` |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 半开区间起点 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 半开区间终点；当前版本为 `NULL` |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |
| `created_at` | DATETIME | 否 | - | ETL 写入时间 | `2026-01-02 02:00:00` | 审计 |
| `updated_at` | DATETIME | 否 | - | ETL 更新时间 | `2026-01-02 02:00:00` | 审计 |

## 7. MySQL 8 实现要点

本模型面向 MySQL 8（InnoDB）。本节说明约束如何落地；Batch 1 编写实际 DDL 并验证。

### 7.1 存储与基础类型

- 存储引擎 InnoDB（支持事务、外键、生成列索引）。
- 源表主键使用 `BIGINT AUTO_INCREMENT`（或应用层雪花 ID，Batch 1 二选一并固定）。
- 金额一律 `DECIMAL`（`DECIMAL(18,2)` 等），禁止 `FLOAT/DOUBLE`。
- 时间使用 `DATETIME`（不带时区），全库统一 `Asia/Shanghai` 语义；应用与 ETL 负责一致写入。
  是否启用 `DATETIME(3)` 亚秒精度用于事件排序，在 Batch 1 决定。
- 字符集 `utf8mb4`；排序规则在 Batch 1 锁定。

### 7.2 业务不变量与执行主体矩阵

| # | 业务不变量 | 执行机制 | 执行主体 |
| --- | --- | --- | --- |
| 1 | `(order_id, line_no)` 组合唯一 | 组合唯一索引 | 数据库 |
| 2 | `payment_no`/`event_id`/`checkin_no`/`refund_no`/`change_no` 唯一 | 唯一索引 | 数据库 |
| 3 | `(payment_channel, channel_transaction_id)` 组合唯一 | 组合唯一索引 + NULL 策略 + 质量检查 | 数据库 + 质量 |
| 4 | 同班次同座位至多一条 `ACTIVE` 分配 | 生成列 `active_seat_key` 唯一索引 + 事务 | 数据库 |
| 5 | 每张车票至多一次成功检票 | 生成列 `successful_checkin_key` 唯一索引 | 数据库 |
| 6 | 每张车票至多一次成功退款 | 生成列 `successful_refund_key` 唯一索引 | 数据库 |
| 7 | `SUCCEEDED` 支付必有成功时间；`PAYMENT/REFUND` 成功必有渠道流水号 | CHECK 约束（8.0.16+ 强制）+ 质量检查 | 数据库 + 质量 |
| 8 | 金额非负、起点 ≠ 终点（城市/站点）、`REVERSAL` 必引用原流水 | CHECK 约束 | 数据库 |
| 9 | 分配状态与 `released_at` 一致 | CHECK 约束 | 数据库 |
| 10 | 改签 `COMPLETED` ⇒ 新票存在且 ≠ 原票 | CHECK 约束 | 数据库 |
| 11 | 状态机迁移合法（订单/运单/车票/班次等） | 应用事务校验 + 数据质量检查 | 应用 + 质量 |
| 12 | 组织层级无环、不得自引用父级 | CHECK（不自引用）+ 应用 + 质量检查 | 应用 + 质量 |
| 13 | 车辆/司机无时间重叠的活跃任务 | 事务 + 质量检查 | 应用 + 质量 |
| 14 | 订单金额与明细汇总一致 | 数据质量检查 | 质量 |
| 15 | `SUCCEEDED` 退款金额 ≤ 票实付分摊金额 | 应用事务 + 质量检查 | 应用 + 质量 |
| 16 | SCD2 单一当前版本、区间不重叠（数仓层） | ETL 构建 + 质量检查 | 数仓 |

### 7.3 可空唯一列策略汇总

| 表.字段 | NULL 允许场景 | NULL 时的重复防护 |
| --- | --- | --- |
| `freight_payment.channel_transaction_id` | `ADJUSTMENT`、未成功尝试 | 组合唯一键不拦 NULL；靠 `payment_no` 唯一 + 幂等提交 + 质量检查（成功行必须非 NULL） |
| `passenger_refund.channel_refund_id` | 失败/取消尝试 | 同上；成功行必须非 NULL（质量检查） |
| `passenger_seat_allocation.active_seat_key` | `RELEASED` 行 | NULL 行互不冲突属预期；活跃占用由唯一索引强制 |
| `passenger_checkin.successful_checkin_key` | 失败/撤销尝试 | 同上 |
| `passenger_refund.successful_refund_key` | 非成功退款 | 同上 |

### 7.4 座位分配事务流程

```text
1. BEGIN
2. 对目标班次行加锁（SELECT ... FOR UPDATE），串行化同班次并发购票
3. 校验：班次状态可售、planned_capacity 未超、目标座位无 ACTIVE 分配
4. 创建/更新车票（ISSUED）
5. 插入 passenger_seat_allocation（ACTIVE，active_seat_key 由生成列计算）
6. COMMIT
7. 任一步失败：ROLLBACK，车票与分配同时不生效
```

- 并发冲突：两个事务同时抢同一座位时，后者在第 5 步被 `active_seat_key` 唯一索引拒绝，
  回滚并返回“座位不可用”。
- 释放：退票/改签/取消/过期成功后将分配置为 `RELEASED` 并写 `released_at`；
  历史分配行永久保留。
- 改签：原票分配释放；新票在新班次上按同一流程创建分配。

### 7.5 常用查询索引规划

| 表 | 建议索引（唯一索引除外） |
| --- | --- |
| `freight_order` | `(customer_id, order_date)`、`(order_date)`、`(sales_org_id, order_date)` |
| `freight_order_detail` | `(order_id)`（组合唯一键已覆盖订单内查询） |
| `freight_waybill` | `(order_id)`、`(vehicle_id, planned_pickup_time)`、`(driver_id, planned_pickup_time)`、`(waybill_status)` |
| `freight_tracking` | `(waybill_id, event_time)`、`(received_at)` |
| `freight_payment` | `(order_id)`、`(payment_status)`、`(paid_at)` |
| `freight_exception` | `(waybill_id)`、`(handling_status)`、`(occurred_at)` |
| `passenger_ticket` | `(schedule_id, ticket_status)`、`(passenger_order_id)`、`(passenger_id)` |
| `passenger_schedule` | `(route_id, planned_departure_time)`、`(vehicle_id, planned_departure_time)` |
| `passenger_checkin` | `(ticket_id)`、`(schedule_id, checkin_time)` |
| `passenger_refund` | `(ticket_id)`、`(refund_status)` |
| `passenger_change` | `(original_ticket_id)`、`(new_ticket_id)` |
| `passenger_seat_allocation` | `(schedule_id)`、`(ticket_id)`（活跃唯一键已建唯一索引） |

索引最终以 Batch 1 DDL 与慢查询验证为准。

## 8. 待细化事项

以下问题不在 Batch 0.1 强行定稿，将在 Batch 1 源库实现和 Batch 2 数仓建模时验证：

1. 枚举值、状态迁移与 CHECK 约束的最终集合（Batch 1 以 DDL 固化并测试）；
2. 订单优惠分摊到车票 `paid_share_amount` 的精确规则与舍入（Batch 1）；
3. 改签差价/手续费的收付流水承载方式：当前记录在改签行；是否需要独立客运收付流水表
   在 Batch 1 评审；
4. 车辆/司机活跃任务时间不重叠的更强约束方案（当前为事务 + 质量检查）；
5. 班次车辆分配历史（当前仅当前车辆字段；如需完整历史另建分配表）；
6. 轨迹/事件迟到窗口与分区回溯策略（Batch 5/6）；
7. 时区、跨日运输和跨零点班次的业务日期归属专门测试（Batch 1）；
8. 敏感字段哈希算法与盐管理（Batch 1）；
9. `dim_date` 节假日数据来源与规则版本化（Batch 2）；
10. 是否启用 `DATETIME(3)` 亚秒精度（Batch 1）。

本字典是设计修订稿，不表示源库、表或约束已经创建。
