# 数据字典（初稿）

> 文档状态：Batch 0 初稿，尚未实现
>
> 适用对象：未来 MySQL 业务源库 `logistics_source` 与统一维度层的逻辑模型
>
> 重要说明：本字典用于指导 Batch 1 源库和 Batch 2 数仓模型实现。字段、枚举和约束尚
> 未经过真实数据库执行验证；Batch 1/2 将根据业务关系、生成器约束和测试结果细化。
> 所有示例均为**示意性合成值**，不代表真实客户、乘客或交易。

## 1. 约定

### 1.1 命名与类型

- 表名和字段名使用 `snake_case`；主键统一以 `_id` 结尾，业务编号以 `_no` 结尾。
- 源库主键使用 `BIGINT`；维度表使用 `BIGINT` 代理键 `*_key`，并保留源业务键。
- 金额使用 `DECIMAL(18,2)`，重量使用 `DECIMAL(12,3)`，体积使用 `DECIMAL(12,4)`，
  经纬度使用 `DECIMAL(10,6)`。
- 业务时间使用 `DATETIME`，按 `Asia/Shanghai` 解释；日期使用 `DATE`；不使用字符串保存时间。
- 金额不能使用浮点类型；所有金额字段均以人民币 `CNY` 为初始范围。
- 状态字段使用大写英文枚举；枚举最终以 Batch 1 的约束/校验实现和测试为准。
- 所有源表包含 `created_at`；可更新表包含 `updated_at`。是否允许为空在字段表中明确。
- 敏感字段只保存哈希或脱敏值；本文示例不得用于构造真实身份数据。

### 1.2 字段表头说明

| 列 | 含义 |
| --- | --- |
| 字段 | 数据库字段名 |
| 类型 | 建议的 MySQL 逻辑类型 |
| 可空 | “是”表示允许 `NULL`，“否”表示 `NOT NULL` |
| 键 | `PK` 主键、`UK` 唯一键、`NK` 自然键、`FK` 外键/逻辑引用、`-` 普通字段 |
| 含义 | 业务含义 |
| 示例 | 仅用于说明格式的合成值 |
| 业务约束 | 值域、关系、状态或一致性要求 |

### 1.3 公共约束

1. 所有业务编号 `*_no` 在对应表内唯一，不允许仅靠自增 ID 与外部系统交互。
2. 所有外键在源库中应使用真实外键或等价的完整性校验；数仓层使用逻辑引用与质量规则。
3. 所有状态迁移必须符合 [business_requirements.md](business_requirements.md) 的状态机。
4. `created_at <= updated_at`；实际时间不得早于其业务前提（如签收早于提货需标记异常）。
5. 金额字段非负，除明确允许为负的差额/调整字段；合计金额需满足表内业务校验。
6. 允许取消的记录必须保留，并通过状态和取消原因表达，不能物理删除。
7. 枚举值以本文列出的候选值为基线，Batch 1 通过数据库 `CHECK`/字典表或应用层校验固化。

## 2. 实体关系概览

```text
freight_customer 1 ── N freight_order 1 ── N freight_order_detail
                              │
                              ├── N freight_waybill 1 ── N freight_tracking
                              │          │
                              │          ├── N freight_exception
                              │          └── N freight_payment
                              └── N freight_payment

passenger_info 1 ── N passenger_order 1 ── N passenger_ticket
                                                 │
    passenger_schedule 1 ── N passenger_ticket   ├── N passenger_checkin
             │                                   ├── N passenger_refund
             ├── N passenger_checkin             └── N passenger_change
             └── passenger_route / passenger_station / passenger_vehicle

统一维度：dim_date, dim_city, dim_station, dim_route, dim_vehicle,
          dim_customer, dim_organization, dim_driver
```

## 3. 货运业务源表

### 3.1 `freight_customer`

- 粒度：一行一个货运客户。
- 主键：`customer_id`。业务唯一键：`customer_code`。
- 关系：一个客户对应多个 `freight_order`、`freight_payment`。
- 目标：经清洗后进入 `dim_customer`，`source_domain = FREIGHT`。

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
| `updated_at` | DATETIME | 否 | - | 源记录更新时间 | `2026-01-02 09:00:00` | 每次有效变更更新 |

业务约束：存在历史订单的客户只能停用，不能物理删除。

### 3.2 `freight_order`

- 粒度：一行一次货运订单。
- 主键：`order_id`。业务唯一键：`order_no`。
- 关系：属于一个客户；拥有多条订单明细；可拆分为多个运单；可关联多笔支付。
- 目标：进入 `dwd_freight_order_detail` 的订单侧，并参与 `dws_freight_daily`。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `order_id` | BIGINT | 否 | PK | 订单内部 ID | `20001` | 表内唯一 |
| `order_no` | VARCHAR(32) | 否 | UK | 订单编号 | `FO202601020001` | 表内唯一；建议包含日期与序列 |
| `customer_id` | BIGINT | 否 | FK | 下单客户 | `10001` | 引用有效 `freight_customer` |
| `sales_org_id` | BIGINT | 否 | FK | 销售/归属组织 | `30001` | 引用 `dim_organization` 源组织 |
| `order_date` | DATE | 否 | - | 业务下单日期 | `2026-01-02` | 用于业务日期口径 |
| `origin_city_id` | BIGINT | 否 | FK | 起始城市 | `310100` | 引用城市主数据 |
| `dest_city_id` | BIGINT | 否 | FK | 目的城市 | `320100` | 与起点不同 |
| `requested_pickup_time` | DATETIME | 否 | - | 客户要求提货时间 | `2026-01-03 08:00:00` | 可早于 `order_date` 的业务解释需质量检查 |
| `requested_delivery_time` | DATETIME | 否 | - | 客户要求送达时间 | `2026-01-04 18:00:00` | 不早于要求的提货时间 |
| `total_freight_amount` | DECIMAL(18,2) | 否 | - | 订单记录金额 | `1250.00` | `>= 0`，与明细汇总的差异受规则监控 |
| `currency` | CHAR(3) | 否 | - | 币种 | `CNY` | 本阶段固定 `CNY` |
| `order_status` | VARCHAR(20) | 否 | - | 订单状态 | `CONFIRMED` | 见订单状态机 |
| `cancel_reason` | VARCHAR(255) | 是 | - | 取消原因 | `客户计划调整` | `order_status=CANCELLED` 时不应为空 |
| `cancelled_at` | DATETIME | 是 | - | 取消时间 | `2026-01-02 15:30:00` | 不早于 `created_at` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-02 10:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-02 10:30:00` | 状态变化时刷新 |

业务约束：一个订单可以有多个运单；订单取消时若存在执行中运单，必须先处理运单。

### 3.3 `freight_order_detail`

- 粒度：一行一个货运订单货物明细行。
- 主键：`order_detail_id`。业务唯一键：`(order_id, line_no)`。
- 关系：多行属于一个 `freight_order`。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `order_detail_id` | BIGINT | 否 | PK | 明细内部 ID | `21001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 所属订单 | `20001` | 引用 `freight_order` |
| `line_no` | INT | 否 | UK | 订单内行号 | `1` | 同一订单内唯一且 `> 0` |
| `cargo_name` | VARCHAR(128) | 否 | - | 货物名称 | `示例机械配件` | 非空 |
| `cargo_category` | VARCHAR(32) | 否 | - | 货物分类 | `GENERAL` | 受控枚举，Batch 1 固化 |
| `package_count` | INT | 否 | - | 件数 | `20` | `> 0` |
| `weight_kg` | DECIMAL(12,3) | 否 | - | 总重量（千克） | `1500.500` | `> 0` |
| `volume_m3` | DECIMAL(12,4) | 否 | - | 总体积（立方米） | `8.2500` | `>= 0` |
| `declared_value` | DECIMAL(18,2) | 是 | - | 申报价值 | `50000.00` | `>= 0`；空表示未申报 |
| `temperature_control` | TINYINT(1) | 否 | - | 是否温控 | `0` | 只能为 `0/1` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-02 10:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-02 10:00:00` | 每次更新刷新 |

业务约束：订单至少有一条明细；明细行号在订单内不重复。

### 3.4 `freight_waybill`

- 粒度：一行一个运单（实际承运执行单元）。
- 主键：`waybill_id`。业务唯一键：`waybill_no`。
- 关系：属于一个订单；可关联多个轨迹、异常和支付；在分配后引用车辆、司机、线路。
- 目标：进入 `dwd_freight_waybill_detail`，形成按日快照事实。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `waybill_id` | BIGINT | 否 | PK | 运单内部 ID | `22001` | 表内唯一 |
| `waybill_no` | VARCHAR(32) | 否 | UK | 运单编号 | `FW202601030001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 所属订单 | `20001` | 引用 `freight_order`，不可跨客户 |
| `vehicle_id` | BIGINT | 是 | FK | 承运车辆 | `40001` | `ASSIGNED` 及之后状态应非空 |
| `driver_id` | BIGINT | 是 | FK | 承运司机 | `50001` | `ASSIGNED` 及之后状态应非空 |
| `route_id` | BIGINT | 是 | FK | 规划线路 | `60001` | 分配后应非空 |
| `origin_city_id` | BIGINT | 否 | FK | 运单起点城市 | `310100` | 引用城市主数据 |
| `dest_city_id` | BIGINT | 否 | FK | 运单终点城市 | `320100` | 与起点不同 |
| `planned_pickup_time` | DATETIME | 否 | - | 计划提货时间 | `2026-01-03 08:00:00` | 不晚于计划送达 |
| `planned_delivery_time` | DATETIME | 否 | - | 计划送达时间 | `2026-01-04 18:00:00` | 晚于计划提货 |
| `actual_pickup_time` | DATETIME | 是 | - | 实际提货时间 | `2026-01-03 08:45:00` | `PICKED_UP` 及之后非空 |
| `actual_delivery_time` | DATETIME | 是 | - | 实际签收/送达时间 | `2026-01-04 20:10:00` | `SIGNED` 时非空；可晚于计划 |
| `waybill_status` | VARCHAR(20) | 否 | - | 运单状态 | `IN_TRANSIT` | 见运单状态机 |
| `cancel_reason` | VARCHAR(255) | 是 | - | 取消原因 | `车辆调度调整` | `CANCELLED` 时非空 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-02 11:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-03 08:45:00` | 状态变化时刷新 |

业务约束：同一订单可有多个运单；一个运单只能属于一个订单；计划时间与实际时间需通过质量规则校验。

### 3.5 `freight_vehicle`

- 粒度：一行一辆货运车辆。
- 主键：`vehicle_id`。业务唯一键：`vehicle_no`、`plate_no`。
- 关系：可被多个运单在不同时间引用；归属一个运营组织。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `vehicle_id` | BIGINT | 否 | PK | 车辆内部 ID | `40001` | 表内唯一 |
| `vehicle_no` | VARCHAR(32) | 否 | UK | 车辆业务编号 | `FV000001` | 表内唯一 |
| `plate_no` | VARCHAR(16) | 否 | UK | 车牌号（合成） | `沪A00001` | 表内唯一；不得使用真实车辆信息 |
| `vehicle_type` | VARCHAR(32) | 否 | - | 车型 | `BOX_TRUCK` | 受控枚举 |
| `load_capacity_kg` | DECIMAL(12,3) | 否 | - | 额定载重 | `10000.000` | `> 0` |
| `volume_capacity_m3` | DECIMAL(12,4) | 否 | - | 额定容积 | `45.0000` | `> 0` |
| `ownership_type` | VARCHAR(16) | 否 | - | 自有/外协 | `OWNED` | `OWNED/OUTSOURCED` |
| `operator_org_id` | BIGINT | 否 | FK | 运营组织 | `30001` | 引用组织主数据 |
| `operation_status` | VARCHAR(20) | 否 | - | 运营状态 | `AVAILABLE` | `AVAILABLE/IN_USE/MAINTENANCE/RETIRED` |
| `current_city_id` | BIGINT | 是 | FK | 当前所在城市 | `310100` | 引用城市主数据；未知时为空 |
| `registration_date` | DATE | 否 | - | 注册日期 | `2024-05-20` | 不晚于当前日期 |
| `insurance_expiry_date` | DATE | 是 | - | 保险到期日 | `2027-05-19` | 到期车辆仍保留历史 |
| `status` | VARCHAR(16) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-05-20 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 状态变化时刷新 |

业务约束：停用车辆不得被新运单分配；历史运单仍可查询该车辆。

### 3.6 `freight_driver`

- 粒度：一行一名货运司机。
- 主键：`driver_id`。业务唯一键：`driver_no`、`driver_license_no_hash`。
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
| `org_id` | BIGINT | 否 | FK | 所属组织 | `30001` | 引用组织主数据 |
| `employment_status` | VARCHAR(20) | 否 | - | 任职状态 | `ACTIVE` | `ACTIVE/LEAVE/TERMINATED` |
| `hire_date` | DATE | 否 | - | 入职日期 | `2023-03-01` | 不晚于终止日期 |
| `status` | VARCHAR(16) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2023-03-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 状态变化时刷新 |

业务约束：停用/离职司机不得被新运单分配；证件信息仅保存哈希与脱敏值。

### 3.7 `freight_route`

- 粒度：一行一条货运线路主数据。
- 主键：`route_id`。业务唯一键：`route_code`。
- 关系：可被多个运单引用。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `route_id` | BIGINT | 否 | PK | 线路内部 ID | `60001` | 表内唯一 |
| `route_code` | VARCHAR(32) | 否 | UK | 线路编号 | `FR-SHA-NKG-01` | 表内唯一 |
| `origin_city_id` | BIGINT | 否 | FK | 起点城市 | `310100` | 引用城市主数据 |
| `dest_city_id` | BIGINT | 否 | FK | 终点城市 | `320100` | 与起点不同 |
| `distance_km` | DECIMAL(10,2) | 否 | - | 参考里程 | `312.50` | `> 0` |
| `estimated_hours` | DECIMAL(8,2) | 否 | - | 预计运输时长 | `5.50` | `> 0` |
| `route_type` | VARCHAR(20) | 否 | - | 线路类型 | `LINEHAUL` | `LINEHAUL/DISTRIBUTION` |
| `status` | VARCHAR(16) | 否 | - | 线路状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：停用线路不能用于新建运单，但历史运单仍可关联。

### 3.8 `freight_tracking`

- 粒度：一行一条运单轨迹事件。
- 主键：`tracking_id`。业务唯一键：`event_id`。
- 关系：多条轨迹属于一个运单；事件可能重复、迟到、乱序。
- 目标：进入 `dwd_freight_tracking_event`，为不可变事件事实。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `tracking_id` | BIGINT | 否 | PK | 轨迹记录内部 ID | `70001` | 表内唯一 |
| `event_id` | VARCHAR(64) | 否 | UK | 轨迹事件幂等 ID | `trk-20260103-0001` | 全局唯一；重复上报不得重复入库/计数 |
| `waybill_id` | BIGINT | 否 | FK | 所属运单 | `22001` | 引用 `freight_waybill` |
| `event_time` | DATETIME | 否 | - | 事件发生时间 | `2026-01-03 10:15:00` | 业务时间；用于排序/窗口 |
| `event_type` | VARCHAR(32) | 否 | - | 事件类型 | `IN_TRANSIT` | 受控枚举，如 `PICKUP/IN_TRANSIT/ARRIVE/SIGNED` |
| `city_id` | BIGINT | 是 | FK | 事件所在城市 | `330100` | 引用城市主数据 |
| `longitude` | DECIMAL(10,6) | 是 | - | 经度 | `120.155100` | `[-180,180]`；与纬度成对为空/非空 |
| `latitude` | DECIMAL(10,6) | 是 | - | 纬度 | `30.274100` | `[-90,90]`；与经度成对 |
| `location_desc` | VARCHAR(255) | 是 | - | 位置描述 | `示例服务区` | 不写入真实地址 |
| `event_source` | VARCHAR(20) | 否 | - | 事件来源 | `DRIVER_APP` | `DRIVER_APP/DEVICE/API/MANUAL` |
| `received_at` | DATETIME | 否 | - | 服务端接收时间 | `2026-01-03 10:16:02` | 可晚于 `event_time`；用于时延分析 |
| `created_at` | DATETIME | 否 | - | 入库时间 | `2026-01-03 10:16:03` | 不得早于 `received_at` |

业务约束：`event_id` 唯一；事件时间不得晚于入库时间超过合理阈值；同一运单可有重复时间但事件 ID 不同。

### 3.9 `freight_payment`

- 粒度：一行一笔支付/退款/调整流水。
- 主键：`payment_id`。业务唯一键：`payment_no`，以及渠道流水号与支付渠道组合。
- 关系：必须关联订单/客户；可选关联运单；一对多关系通过多次流水体现。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `payment_id` | BIGINT | 否 | PK | 支付流水内部 ID | `80001` | 表内唯一 |
| `payment_no` | VARCHAR(32) | 否 | UK | 支付业务编号 | `FP202601040001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 关联订单 | `20001` | 引用 `freight_order` |
| `waybill_id` | BIGINT | 是 | FK | 关联运单 | `22001` | 若填写，必须属于同一订单 |
| `customer_id` | BIGINT | 否 | FK | 付款客户 | `10001` | 与订单客户一致 |
| `payment_type` | VARCHAR(20) | 否 | - | 流水类型 | `PAY` | `PAY/REFUND/ADJUSTMENT` |
| `amount` | DECIMAL(18,2) | 否 | - | 流水金额 | `1250.00` | `> 0`；方向由类型表示 |
| `currency` | CHAR(3) | 否 | - | 币种 | `CNY` | 本阶段固定 `CNY` |
| `payment_status` | VARCHAR(20) | 否 | - | 支付状态 | `SUCCEEDED` | 见支付状态机 |
| `payment_channel` | VARCHAR(20) | 否 | - | 支付渠道 | `BANK_TRANSFER` | 受控枚举 |
| `channel_transaction_id` | VARCHAR(64) | 是 | UK | 渠道流水号（脱敏/占位） | `CH-TXN-000001` | 同一渠道内唯一；不得使用真实凭证 |
| `paid_at` | DATETIME | 是 | - | 支付成功时间 | `2026-01-04 09:30:00` | `SUCCEEDED` 时非空 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-04 09:29:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-04 09:30:00` | 状态变化时刷新 |

业务约束：只将 `SUCCEEDED` 且未全额冲减的支付计入收入；同一渠道流水号不得重复入账。

### 3.10 `freight_exception`

- 粒度：一行一个运输异常事件。
- 主键：`exception_id`。业务唯一键：`exception_no`。
- 关系：必须关联订单/运单；可关联处理组织。
- 目标：参与 `dwd_freight_waybill_detail` 异常标记和 `ads_transport_exception`。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `exception_id` | BIGINT | 否 | PK | 异常内部 ID | `90001` | 表内唯一 |
| `exception_no` | VARCHAR(32) | 否 | UK | 异常编号 | `FE202601040001` | 表内唯一 |
| `order_id` | BIGINT | 否 | FK | 关联订单 | `20001` | 引用 `freight_order` |
| `waybill_id` | BIGINT | 是 | FK | 关联运单 | `22001` | 若填写，必须属于同一订单 |
| `exception_type` | VARCHAR(32) | 否 | - | 异常类型 | `DELAY` | `DELAY/DAMAGE/VEHICLE_FAILURE/ADDRESS/DELIVERY_DISPUTE/OTHER` |
| `exception_level` | VARCHAR(16) | 否 | - | 等级 | `HIGH` | `LOW/MEDIUM/HIGH/CRITICAL` |
| `occurred_at` | DATETIME | 否 | - | 实际发生时间 | `2026-01-03 14:00:00` | 不得晚于上报时间 |
| `reported_at` | DATETIME | 否 | - | 上报时间 | `2026-01-03 14:10:00` | 用于及时性指标 |
| `handling_org_id` | BIGINT | 是 | FK | 处理组织 | `30001` | 引用组织主数据 |
| `handling_status` | VARCHAR(20) | 否 | - | 处理状态 | `HANDLING` | 见异常状态机 |
| `resolved_at` | DATETIME | 是 | - | 解决时间 | `2026-01-03 20:00:00` | 仅解决/关闭后填写 |
| `description` | VARCHAR(500) | 否 | - | 异常描述 | `示例：道路管制导致延误` | 不得包含个人敏感信息 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-03 14:10:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-03 20:00:00` | 状态变化时刷新 |

业务约束：异常关闭不自动关闭运单；`resolved_at >= occurred_at`。

## 4. 客运业务源表

### 4.1 `passenger_info`

- 粒度：一行一名乘客。
- 主键：`passenger_id`。业务唯一键：`passenger_no`、`id_number_hash`。
- 目标：经清洗后进入 `dim_customer`，`source_domain = PASSENGER`，同时保留乘客特有脱敏属性。
- 隐私：只保存证件号/手机号的哈希和脱敏值，不保存明文。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_id` | BIGINT | 否 | PK | 乘客内部 ID | `110001` | 表内唯一 |
| `passenger_no` | VARCHAR(32) | 否 | UK | 乘客编号 | `P000001` | 表内唯一 |
| `passenger_name` | VARCHAR(64) | 否 | - | 姓名（合成） | `王五` | 不使用真实身份 |
| `gender` | CHAR(1) | 是 | - | 性别 | `F` | `M/F/U` |
| `birth_date` | DATE | 是 | - | 出生日期 | `1990-01-01` | 不得晚于当前日期 |
| `id_type` | VARCHAR(16) | 否 | - | 证件类型 | `ID_CARD` | `ID_CARD/PASSPORT/OTHER` |
| `id_number_hash` | CHAR(64) | 否 | UK | 证件号哈希 | `c3d4...64位十六进制` | 不存明文；表内唯一 |
| `id_number_masked` | VARCHAR(32) | 否 | - | 证件号脱敏 | `****0000` | 仅脱敏值 |
| `phone_hash` | CHAR(64) | 是 | - | 手机号哈希 | `e5f6...64位十六进制` | 可用于匹配，不建全局唯一约束 |
| `phone_masked` | VARCHAR(32) | 是 | - | 手机号脱敏 | `137****0000` | 仅脱敏值 |
| `registration_channel` | VARCHAR(20) | 否 | - | 注册渠道 | `APP` | `APP/WEB/COUNTER/AGENT` |
| `registered_at` | DATETIME | 否 | - | 注册时间 | `2025-12-01 09:00:00` | 不得晚于 `updated_at` |
| `status` | VARCHAR(16) | 否 | - | 乘客状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2025-12-01 09:00:00` | 表内审计 |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：手机号不作为唯一身份；一个自然人可能对应多个账号的治理问题在质量规则中识别。

### 4.2 `passenger_order`

- 粒度：一行一次乘客购票订单。
- 主键：`passenger_order_id`。业务唯一键：`order_no`。
- 关系：属于一个乘客；包含多张车票；可关联多笔退票/改签。
- 目标：订单支付状态参与 `dws_passenger_daily` 收入及订单指标。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_order_id` | BIGINT | 否 | PK | 乘客订单内部 ID | `120001` | 表内唯一 |
| `order_no` | VARCHAR(32) | 否 | UK | 订单编号 | `PO202601050001` | 表内唯一 |
| `passenger_id` | BIGINT | 否 | FK | 购票乘客 | `110001` | 引用 `passenger_info` |
| `purchase_channel` | VARCHAR(20) | 否 | - | 购票渠道 | `APP` | `APP/WEB/COUNTER/AGENT` |
| `order_time` | DATETIME | 否 | - | 订单创建时间 | `2026-01-05 08:00:00` | 用于业务日期与漏斗 |
| `total_ticket_amount` | DECIMAL(18,2) | 否 | - | 票面总额 | `360.00` | `>= 0` |
| `discount_amount` | DECIMAL(18,2) | 否 | - | 优惠总额 | `20.00` | `>= 0`，不超过票面总额 |
| `payable_amount` | DECIMAL(18,2) | 否 | - | 应付金额 | `340.00` | 应等于票面减优惠（允许规则容差） |
| `paid_amount` | DECIMAL(18,2) | 否 | - | 实付金额 | `340.00` | `>= 0`，不超过合理的应付金额+容差 |
| `order_status` | VARCHAR(20) | 否 | - | 订单状态 | `PAID` | 见乘客订单状态机 |
| `payment_status` | VARCHAR(20) | 否 | - | 支付状态 | `PAID` | `UNPAID/PAID/REFUNDING/PARTIALLY_REFUNDED/REFUNDED` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 08:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-05 08:01:00` | 状态变化时刷新 |

业务约束：支付前取消不产生退款；支付后退票需逐票处理；一个订单可包含多张车票。

### 4.3 `passenger_ticket`

- 粒度：一行一张车票。
- 主键：`ticket_id`。业务唯一键：`ticket_no`。
- 关系：属于一个乘客订单和一个乘客；对应一个班次；可有多个检票尝试、退票申请和改签记录。
- 目标：进入 `dwd_passenger_ticket_detail`，形成按日累计快照。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `ticket_id` | BIGINT | 否 | PK | 车票内部 ID | `130001` | 表内唯一 |
| `ticket_no` | VARCHAR(32) | 否 | UK | 车票编号 | `PT202601050001` | 表内唯一 |
| `passenger_order_id` | BIGINT | 否 | FK | 所属订单 | `120001` | 引用 `passenger_order` |
| `passenger_id` | BIGINT | 否 | FK | 持票乘客 | `110001` | 必须与订单乘客一致 |
| `schedule_id` | BIGINT | 否 | FK | 所属班次 | `140001` | 引用 `passenger_schedule` |
| `origin_station_id` | BIGINT | 否 | FK | 上车站 | `150001` | 必须属于班次线路 |
| `dest_station_id` | BIGINT | 否 | FK | 下车站 | `150003` | 与上车站不同 |
| `seat_no` | VARCHAR(16) | 是 | - | 座位号 | `08A` | 同一班次不可被两张有效票占用 |
| `fare_amount` | DECIMAL(18,2) | 否 | - | 票面票价 | `120.00` | `>= 0` |
| `ticket_type` | VARCHAR(20) | 否 | - | 票种 | `ADULT` | `ADULT/CHILD/STUDENT/DISCOUNT` |
| `ticket_status` | VARCHAR(20) | 否 | - | 车票状态 | `ISSUED` | 见车票状态机 |
| `issued_at` | DATETIME | 否 | - | 出票时间 | `2026-01-05 08:01:00` | 不早于订单时间 |
| `checked_in_at` | DATETIME | 是 | - | 成功检票时间 | `2026-01-06 08:20:00` | `CHECKED_IN/USED` 时非空 |
| `used_at` | DATETIME | 是 | - | 实际使用/完成时间 | `2026-01-06 09:00:00` | 不早于检票时间 |
| `refunded_at` | DATETIME | 是 | - | 退票完成时间 | 空 | `REFUNDED` 时非空 |
| `changed_from_ticket_id` | BIGINT | 是 | FK | 改签来源车票 | 空 | 引用本表；不能等于自身 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 08:01:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 09:00:00` | 状态变化时刷新 |

业务约束：同一座位在有效期间只能对应一张有效/已使用票；车票可退票、改签，但不可同时成功；
原票与新票的改签链路需保留。

### 4.4 `passenger_schedule`

- 粒度：一行一个班次服务实例（特定线路、日期和时间）。
- 主键：`schedule_id`。业务唯一键：`schedule_code`。
- 关系：属于一条线路，使用一辆车，拥有多个车票/检票记录；可延误或取消。
- 目标：进入 `dws_passenger_schedule_daily` 和 `ads_passenger_schedule_monitor`。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `schedule_id` | BIGINT | 否 | PK | 班次内部 ID | `140001` | 表内唯一 |
| `schedule_code` | VARCHAR(32) | 否 | UK | 班次编号 | `PS20260106-001` | 表内唯一，包含服务日期与序列 |
| `route_id` | BIGINT | 否 | FK | 所属线路 | `160001` | 引用 `passenger_route` |
| `vehicle_id` | BIGINT | 是 | FK | 执行车辆 | `170001` | 未分配时可空；发车前应非空 |
| `origin_station_id` | BIGINT | 否 | FK | 起点站 | `150001` | 属于线路起点城市 |
| `dest_station_id` | BIGINT | 否 | FK | 终点站 | `150003` | 与起点不同 |
| `planned_departure_time` | DATETIME | 否 | - | 计划发车时间 | `2026-01-06 09:00:00` | 早于计划到达 |
| `planned_arrival_time` | DATETIME | 否 | - | 计划到达时间 | `2026-01-06 13:30:00` | 晚于计划发车 |
| `actual_departure_time` | DATETIME | 是 | - | 实际发车时间 | `2026-01-06 09:25:00` | 延误场景可晚于计划 |
| `actual_arrival_time` | DATETIME | 是 | - | 实际到达时间 | `2026-01-06 13:50:00` | 不早于实际发车 |
| `planned_capacity` | INT | 否 | - | 计划座位数 | `45` | `> 0` |
| `service_status` | VARCHAR(20) | 否 | - | 班次状态 | `SCHEDULED` | 见班次状态机 |
| `delay_minutes` | INT | 否 | - | 延误分钟数 | `25` | `>= 0`；无延误为 0 |
| `cancellation_reason` | VARCHAR(255) | 是 | - | 取消原因 | 空 | `CANCELLED` 时非空 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-01 10:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 13:50:00` | 状态变化时刷新 |

业务约束：班次取消不删除；实际时间与状态需一致；计划容量与车辆座位数差异需质量校验。

### 4.5 `passenger_route`

- 粒度：一行一条客运线路。
- 主键：`route_id`。业务唯一键：`route_code`。
- 关系：拥有多个班次；连接起点城市和终点城市。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `route_id` | BIGINT | 否 | PK | 线路内部 ID | `160001` | 表内唯一 |
| `route_code` | VARCHAR(32) | 否 | UK | 线路编号 | `PR-SHA-NKG-01` | 表内唯一 |
| `route_name` | VARCHAR(128) | 否 | - | 线路名称 | `上海—南京示例线` | 非空 |
| `origin_city_id` | BIGINT | 否 | FK | 起点城市 | `310100` | 引用城市主数据 |
| `dest_city_id` | BIGINT | 否 | FK | 终点城市 | `320100` | 与起点不同 |
| `distance_km` | DECIMAL(10,2) | 否 | - | 参考里程 | `301.00` | `> 0` |
| `duration_minutes` | INT | 否 | - | 计划时长 | `270` | `> 0` |
| `route_type` | VARCHAR(20) | 否 | - | 线路类型 | `INTERCITY` | `INTERCITY/CITY/TOURIST` |
| `status` | VARCHAR(16) | 否 | - | 线路状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：停用线路不再生成新班次，历史班次保持可查询。

### 4.6 `passenger_station`

- 粒度：一行一个客运站点。
- 主键：`station_id`。业务唯一键：`station_code`。
- 关系：被班次、车票和检票记录引用；属于城市。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `station_id` | BIGINT | 否 | PK | 站点内部 ID | `150001` | 表内唯一 |
| `station_code` | VARCHAR(32) | 否 | UK | 站点编号 | `ST-SHA-01` | 表内唯一 |
| `station_name` | VARCHAR(128) | 否 | - | 站点名称 | `示例上海站` | 合成名称 |
| `city_id` | BIGINT | 否 | FK | 所属城市 | `310100` | 引用城市主数据 |
| `station_type` | VARCHAR(20) | 否 | - | 站点类型 | `TERMINAL` | `TERMINAL/INTERMEDIATE` |
| `address` | VARCHAR(255) | 是 | - | 地址 | `示例市示例区示例路1号` | 合成地址 |
| `longitude` | DECIMAL(10,6) | 是 | - | 经度 | `121.473700` | `[-180,180]` |
| `latitude` | DECIMAL(10,6) | 是 | - | 纬度 | `31.230400` | `[-90,90]` |
| `operation_status` | VARCHAR(20) | 否 | - | 运营状态 | `OPEN` | `OPEN/CLOSED/MAINTENANCE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2024-01-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 09:00:00` | 每次变更刷新 |

业务约束：关闭站点不应生成新班次，历史班次和车票仍可关联。

### 4.7 `passenger_checkin`

- 粒度：一行一次检票尝试。
- 主键：`checkin_id`。业务唯一键：`checkin_no`（或幂等请求 ID）。
- 关系：属于一个车票、乘客和班次；一张车票可有多次失败尝试，至多一次成功。
- 目标：进入 `dwd_passenger_checkin_detail`，为不可变检票事件事实。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `checkin_id` | BIGINT | 否 | PK | 检票记录内部 ID | `180001` | 表内唯一 |
| `checkin_no` | VARCHAR(32) | 否 | UK | 检票业务编号 | `CI202601060001` | 表内唯一，支持幂等 |
| `ticket_id` | BIGINT | 否 | FK | 被检车票 | `130001` | 引用 `passenger_ticket` |
| `passenger_id` | BIGINT | 否 | FK | 乘客 | `110001` | 必须与车票一致 |
| `schedule_id` | BIGINT | 否 | FK | 班次 | `140001` | 必须与车票班次一致 |
| `station_id` | BIGINT | 否 | FK | 检票站点 | `150001` | 应为车票上车站 |
| `checkin_time` | DATETIME | 否 | - | 检票尝试时间 | `2026-01-06 08:20:00` | 不得超过合理时间窗（业务规则） |
| `checkin_channel` | VARCHAR(20) | 否 | - | 检票渠道 | `GATE_SCAN` | `GATE_SCAN/MOBILE/MANUAL` |
| `gate_no` | VARCHAR(16) | 是 | - | 闸机编号 | `G03` | 人工检票可空 |
| `checkin_status` | VARCHAR(16) | 否 | - | 检票结果 | `SUCCESS` | `SUCCESS/FAILED/REVOKED` |
| `failure_reason` | VARCHAR(128) | 是 | - | 失败原因 | 空 | `FAILED` 时非空 |
| `created_at` | DATETIME | 否 | - | 入库时间 | `2026-01-06 08:20:01` | 不得早于检票时间 |

业务约束：同一车票最多一条 `SUCCESS`；重复成功请求按 `checkin_no` 幂等；`REVOKED` 保留审计。

### 4.8 `passenger_refund`

- 粒度：一行一次退票申请/处理记录。
- 主键：`refund_id`。业务唯一键：`refund_no`；正常业务最终最多一条成功退款对应一张车票。
- 关系：属于一张车票和一个乘客订单；可重试，但只有成功状态计入退款金额。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `refund_id` | BIGINT | 否 | PK | 退票记录内部 ID | `190001` | 表内唯一 |
| `refund_no` | VARCHAR(32) | 否 | UK | 退票业务编号 | `RF202601060001` | 表内唯一 |
| `ticket_id` | BIGINT | 否 | FK | 原车票 | `130001` | 引用 `passenger_ticket` |
| `passenger_order_id` | BIGINT | 否 | FK | 所属订单 | `120001` | 必须与车票一致 |
| `request_time` | DATETIME | 否 | - | 申请时间 | `2026-01-05 20:00:00` | 不早于出票时间 |
| `refund_amount` | DECIMAL(18,2) | 否 | - | 退款金额 | `96.00` | `>= 0`；加手续费不超过实付 |
| `fee_amount` | DECIMAL(18,2) | 否 | - | 退票手续费 | `24.00` | `>= 0` |
| `refund_reason` | VARCHAR(128) | 否 | - | 退票原因 | `行程变更` | 受控枚举或自由文本 |
| `refund_status` | VARCHAR(20) | 否 | - | 退款状态 | `SUCCEEDED` | 见退票状态机 |
| `refund_channel` | VARCHAR(20) | 是 | - | 退款渠道 | `ORIGINAL` | 原路退回/人工等 |
| `channel_refund_id` | VARCHAR(64) | 是 | UK | 渠道退款流水（脱敏） | `RF-CH-000001` | 不得使用真实支付凭证 |
| `completed_at` | DATETIME | 是 | - | 退款完成时间 | `2026-01-06 10:00:00` | `SUCCEEDED` 时非空 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 20:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-06 10:00:00` | 状态变化时刷新 |

业务约束：`SUCCEEDED` 的退款必须链接有效车票，且同一车票最多一条成功退款；
退款金额与手续费不超过原订单实付；失败记录可保留重试。

### 4.9 `passenger_change`

- 粒度：一行一次改签记录。
- 主键：`change_id`。业务唯一键：`change_no`。
- 关系：链接原车票与新票；可多次形成改签链。
- 目标：支持车票状态分析、改签率与差价收入计算。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `change_id` | BIGINT | 否 | PK | 改签记录内部 ID | `200001` | 表内唯一 |
| `change_no` | VARCHAR(32) | 否 | UK | 改签业务编号 | `CH202601060001` | 表内唯一 |
| `original_ticket_id` | BIGINT | 否 | FK | 原车票 | `130001` | 引用 `passenger_ticket` |
| `new_ticket_id` | BIGINT | 是 | FK | 新车票 | `130002` | `COMPLETED` 时非空；不能等于原票 |
| `passenger_id` | BIGINT | 否 | FK | 乘客 | `110001` | 与原票乘客一致 |
| `request_time` | DATETIME | 否 | - | 改签申请时间 | `2026-01-05 20:30:00` | 不早于原票出票 |
| `fee_amount` | DECIMAL(18,2) | 否 | - | 改签手续费 | `10.00` | `>= 0` |
| `fare_difference` | DECIMAL(18,2) | 是 | - | 票款差额 | `30.00` | 可为负；说明补款或退款 |
| `change_reason` | VARCHAR(128) | 否 | - | 改签原因 | `时间调整` | 受控枚举或自由文本 |
| `change_status` | VARCHAR(20) | 否 | - | 改签状态 | `COMPLETED` | 见改签状态机 |
| `completed_at` | DATETIME | 是 | - | 完成时间 | `2026-01-05 20:35:00` | `COMPLETED` 时非空 |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2026-01-05 20:30:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-05 20:35:00` | 状态变化时刷新 |

业务约束：同一原票不得同时完成退票和改签；改签链中一张票最多有一个直接新车票；
失败改签不改变原票有效性。

### 4.10 `passenger_vehicle`

- 粒度：一行一辆客运车辆。
- 主键：`passenger_vehicle_id`。业务唯一键：`vehicle_no`、`plate_no`。
- 关系：可服务多个班次；归属运营组织；当前站点可指向站点主数据。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `passenger_vehicle_id` | BIGINT | 否 | PK | 客运车辆内部 ID | `170001` | 表内唯一 |
| `vehicle_no` | VARCHAR(32) | 否 | UK | 车辆业务编号 | `PV000001` | 表内唯一 |
| `plate_no` | VARCHAR(16) | 否 | UK | 车牌号（合成） | `苏A00001` | 表内唯一 |
| `vehicle_type` | VARCHAR(32) | 否 | - | 车型 | `COACH` | 受控枚举 |
| `seat_count` | INT | 否 | - | 座位数 | `45` | `> 0` |
| `operator_org_id` | BIGINT | 否 | FK | 运营组织 | `30001` | 引用组织主数据 |
| `current_station_id` | BIGINT | 是 | FK | 当前站点 | `150001` | 未知时为空 |
| `operation_status` | VARCHAR(20) | 否 | - | 运营状态 | `AVAILABLE` | `AVAILABLE/IN_SERVICE/MAINTENANCE/RETIRED` |
| `manufacture_date` | DATE | 是 | - | 生产日期 | `2023-06-01` | 不晚于当前日期 |
| `status` | VARCHAR(16) | 否 | - | 主数据状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `created_at` | DATETIME | 否 | - | 创建时间 | `2023-06-01 09:00:00` | 不得晚于 `updated_at` |
| `updated_at` | DATETIME | 否 | - | 更新时间 | `2026-01-01 08:00:00` | 每次变更刷新 |

业务约束：停用车辆不得被新班次分配；历史班次保持关联。

## 5. 统一维度表

以下维度不是业务源表的简单复制，而是由 ODS 标准化、去重、映射和 SCD 处理后生成。
代理键在每次装载时稳定分配；同一自然键的不同历史版本使用不同 `*_key`。

SCD2 维度中，字段键列标记的 `NK` 表示“自然键”，不代表该字段在全表唯一。业务唯一约束应理解为
`(自然键, effective_from)`；此外需保证同一自然键最多一个 `is_current = 1` 的版本。
`dim_date` 是 Type 0 静态维，`full_date` 可保持普通 `UK`。

### 5.1 `dim_date`

- 粒度：一行一个日历日期。
- 主键：`date_key`（`yyyyMMdd` 整数）。业务唯一键：`full_date`。
- SCD：Type 0，静态维度，不允许随意变更。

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
| `created_at` | DATETIME | 否 | - | 生成时间 | `2025-12-01 00:00:00` | 维度生成审计 |

### 5.2 `dim_city`

- 粒度：一行一个城市在某个 SCD 版本下的属性快照。
- 主键：`city_key`。自然键：`city_code`；唯一约束为 `(city_code, effective_from)`，
  每个自然键最多一个当前版本。
- SCD：Type 2，城市等级、所属区域等变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `city_key` | BIGINT | 否 | PK | 城市代理键 | `1001` | 每个版本唯一 |
| `city_id` | BIGINT | 否 | - | 源城市 ID | `310100` | 源系统映射，不一定全局唯一时配合代码 |
| `city_code` | VARCHAR(32) | 否 | NK | 城市业务编号 | `CITY-SHA` | 与版本生效时间组合唯一；当前版本各一个 |
| `city_name` | VARCHAR(64) | 否 | - | 城市名称 | `上海` | 非空 |
| `province_code` | VARCHAR(16) | 否 | - | 省级编号 | `31` | 受控地区编码 |
| `province_name` | VARCHAR(64) | 否 | - | 省级名称 | `上海` | 非空 |
| `region` | VARCHAR(32) | 否 | - | 大区 | `EAST` | `EAST/NORTH/SOUTH/CENTRAL/SOUTHWEST/NORTHWEST/NORTHEAST` |
| `city_tier` | SMALLINT | 是 | - | 城市等级 | `1` | `1-5` 或空；规则版本化 |
| `longitude` | DECIMAL(10,6) | 是 | - | 城市中心经度 | `121.473700` | `[-180,180]` |
| `latitude` | DECIMAL(10,6) | 是 | - | 城市中心纬度 | `31.230400` | `[-90,90]` |
| `status` | VARCHAR(16) | 否 | - | 城市状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 版本生效时间 | `2026-01-01 00:00:00` | 同一自然键版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 版本失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

### 5.3 `dim_station`

- 粒度：一行一个站点/货运场站在某个 SCD 版本下的属性快照。
- 主键：`station_key`。自然键：`(source_domain, station_code)`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- SCD：Type 2，站点名称、类型、运营状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `station_key` | BIGINT | 否 | PK | 站点代理键 | `2001` | 每个版本唯一 |
| `station_id` | BIGINT | 否 | - | 源站点 ID | `150001` | 与来源域配合 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `PASSENGER` | `PASSENGER/FREIGHT` |
| `station_code` | VARCHAR(32) | 否 | NK | 站点业务编号 | `ST-SHA-01` | 与来源域、版本生效时间组合唯一 |
| `station_name` | VARCHAR(128) | 否 | - | 站点名称 | `示例上海站` | 非空 |
| `city_key` | BIGINT | 否 | FK | 所属城市代理键 | `1001` | 引用当前/历史 `dim_city` |
| `station_type` | VARCHAR(20) | 否 | - | 站点类型 | `TERMINAL` | `TERMINAL/INTERMEDIATE/FREIGHT_HUB` |
| `address` | VARCHAR(255) | 是 | - | 地址 | `示例市示例区示例路1号` | 合成地址 |
| `longitude` | DECIMAL(10,6) | 是 | - | 经度 | `121.473700` | 范围合法 |
| `latitude` | DECIMAL(10,6) | 是 | - | 纬度 | `31.230400` | 范围合法 |
| `status` | VARCHAR(16) | 否 | - | 当前业务状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

### 5.4 `dim_route`

- 粒度：一行一条货运/客运线路在某个 SCD 版本下的属性快照。
- 主键：`route_key`。自然键：`(source_domain, route_code)`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- SCD：Type 2，里程、计划时长、状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `route_key` | BIGINT | 否 | PK | 线路代理键 | `3001` | 每个版本唯一 |
| `route_id` | BIGINT | 否 | - | 源线路 ID | `60001` | 与来源域组合唯一 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `FREIGHT` | `FREIGHT/PASSENGER` |
| `route_code` | VARCHAR(32) | 否 | NK | 线路业务编号 | `FR-SHA-NKG-01` | 与来源域、版本生效时间组合唯一 |
| `route_name` | VARCHAR(128) | 是 | - | 线路名称 | `上海—南京示例线` | 货运线路可为空 |
| `transport_mode` | VARCHAR(16) | 否 | - | 运输方式 | `FREIGHT` | `FREIGHT/PASSENGER`，与来源域一致 |
| `origin_city_key` | BIGINT | 否 | FK | 起点城市代理键 | `1001` | 引用 `dim_city` |
| `dest_city_key` | BIGINT | 否 | FK | 终点城市代理键 | `1002` | 与起点不同 |
| `distance_km` | DECIMAL(10,2) | 否 | - | 参考里程 | `301.00` | `> 0` |
| `status` | VARCHAR(16) | 否 | - | 线路状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

### 5.5 `dim_vehicle`

- 粒度：一行一辆货运或客运车辆在某个 SCD 版本下的属性快照。
- 主键：`vehicle_key`。自然键：`(source_domain, vehicle_code)`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- SCD：Type 2，车型、载重/座位数、运营组织、状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `vehicle_key` | BIGINT | 否 | PK | 车辆代理键 | `4001` | 每个版本唯一 |
| `vehicle_id` | BIGINT | 否 | - | 源车辆 ID | `170001` | 与来源域组合唯一 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `PASSENGER` | `FREIGHT/PASSENGER` |
| `vehicle_code` | VARCHAR(32) | 否 | NK | 车辆业务编号 | `PV000001` | 与来源域、版本生效时间组合唯一 |
| `plate_no` | VARCHAR(16) | 否 | NK | 车牌号 | `苏A00001` | 与来源域、版本生效时间组合唯一；合成值 |
| `transport_mode` | VARCHAR(16) | 否 | - | 运输方式 | `PASSENGER` | `FREIGHT/PASSENGER` |
| `vehicle_type` | VARCHAR(32) | 否 | - | 车型 | `COACH` | 受控枚举 |
| `seat_count` | INT | 是 | - | 座位数 | `45` | 客运 `> 0`；货运可为空 |
| `load_capacity_kg` | DECIMAL(12,3) | 是 | - | 额定载重 | 空 | 货运 `> 0`；客运可为空 |
| `volume_capacity_m3` | DECIMAL(12,4) | 是 | - | 额定容积 | 空 | 货运 `> 0`，客运可空 |
| `operator_org_id` | BIGINT | 否 | FK | 运营组织 | `30001` | 引用组织 |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

### 5.6 `dim_customer`

- 粒度：一行一个客户主体在某个 SCD 版本下的属性快照。
- 主键：`customer_key`。自然键：`(source_domain, source_customer_id)`；唯一约束包含
  `effective_from`，每个自然键最多一个当前版本。
- 来源：货运客户、乘客及其他未来客户主体；统一为客户分析入口。
- SCD：Type 2，名称、类型、信用/联系方式、状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `customer_key` | BIGINT | 否 | PK | 客户代理键 | `5001` | 每个版本唯一 |
| `source_domain` | VARCHAR(16) | 否 | - | 来源业务域 | `FREIGHT` | `FREIGHT/PASSENGER/OTHER` |
| `source_customer_id` | BIGINT | 否 | - | 源客户/乘客 ID | `10001` | 与来源域组合唯一 |
| `customer_code` | VARCHAR(32) | 否 | NK | 统一客户业务编号 | `FC000001` | 与来源域、版本生效时间组合唯一 |
| `customer_name` | VARCHAR(128) | 否 | - | 客户名称/脱敏姓名 | `示例物流客户A` | 不写入真实身份 |
| `customer_type` | VARCHAR(24) | 否 | - | 客户类型 | `FREIGHT_ENTERPRISE` | `FREIGHT_ENTERPRISE/FREIGHT_INDIVIDUAL/PASSENGER` |
| `industry` | VARCHAR(64) | 是 | - | 行业 | `MANUFACTURING` | 乘客/个人可为空 |
| `city_key` | BIGINT | 是 | FK | 所在城市代理键 | `1001` | 引用 `dim_city` |
| `credit_level` | VARCHAR(16) | 是 | - | 信用等级 | `A` | `A/B/C/D/UNRATED`；客运可空 |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

隐私约束：货运联系人、乘客姓名/证件/手机不以明文进入该维度；展示使用脱敏属性或单独受控表。

### 5.7 `dim_organization`

- 粒度：一行一个组织在某个 SCD 版本下的属性快照。
- 主键：`org_key`。自然键：`org_code`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- 组织包括销售、调度、运营、财务、站点等；货运和客运共用组织树。
- SCD：Type 2，名称、层级、区域和状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `org_key` | BIGINT | 否 | PK | 组织代理键 | `6001` | 每个版本唯一 |
| `org_id` | BIGINT | 否 | - | 源组织 ID | `30001` | 源系统内唯一 |
| `org_code` | VARCHAR(32) | 否 | NK | 组织业务编号 | `ORG-SHA-OPS` | 与版本生效时间组合唯一；当前版本各一个 |
| `org_name` | VARCHAR(128) | 否 | - | 组织名称 | `示例华东运营部` | 合成名称 |
| `org_type` | VARCHAR(24) | 否 | - | 组织类型 | `OPERATIONS` | `SALES/OPERATIONS/FINANCE/STATION/HEADQUARTERS` |
| `parent_org_code` | VARCHAR(32) | 是 | - | 上级组织编号 | `ORG-HQ` | 不能形成环；根组织为空 |
| `region` | VARCHAR(32) | 是 | - | 所属区域 | `EAST` | 与城市区域体系一致 |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

### 5.8 `dim_driver`

- 粒度：一行一名司机在某个 SCD 版本下的属性快照。
- 主键：`driver_key`。自然键：`driver_no`；唯一约束包含 `effective_from`，
  每个自然键最多一个当前版本。
- SCD：Type 2，准驾车型、组织、任职/状态变化保留历史。

| 字段 | 类型 | 可空 | 键 | 含义 | 示例 | 业务约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `driver_key` | BIGINT | 否 | PK | 司机代理键 | `7001` | 每个版本唯一 |
| `driver_id` | BIGINT | 否 | - | 源司机 ID | `50001` | 源系统内唯一 |
| `driver_no` | VARCHAR(32) | 否 | NK | 司机业务编号 | `FD000001` | 与版本生效时间组合唯一；当前版本各一个 |
| `driver_name` | VARCHAR(64) | 否 | - | 姓名（脱敏/合成） | `李*` | 不写入真实身份 |
| `license_type` | VARCHAR(16) | 否 | - | 准驾车型 | `A2` | 受控枚举 |
| `org_id` | BIGINT | 否 | FK | 所属组织 | `30001` | 引用组织 |
| `employment_status` | VARCHAR(20) | 否 | - | 任职状态 | `ACTIVE` | `ACTIVE/LEAVE/TERMINATED` |
| `status` | VARCHAR(16) | 否 | - | 当前状态 | `ACTIVE` | `ACTIVE/INACTIVE` |
| `effective_from` | DATETIME | 否 | - | 生效时间 | `2026-01-01 00:00:00` | 版本区间不重叠 |
| `effective_to` | DATETIME | 是 | - | 失效时间 | 空 | 当前版本为空 |
| `is_current` | TINYINT(1) | 否 | - | 是否当前版本 | `1` | 每个自然键最多一个 `1` |
| `version_number` | INT | 否 | - | 版本序号 | `1` | 从 1 递增 |

## 6. 待细化事项

以下问题不在 Batch 0 强行定稿，将在 Batch 1 源库实现和 Batch 2 数仓建模时验证：

1. 枚举值、状态迁移和数据库级约束的最终集合；
2. 自然键在不同业务域间是否冲突，代理键分配规则是否稳定；
3. 订单金额、票款、退款、手续费和差额的精确小数舍入；
4. 支付与退款的幂等键、渠道流水号唯一范围；
5. 车票座位唯一性在有退票/改签时的部分唯一索引方案；
6. 一个订单中多张票的状态聚合算法；
7. 轨迹/事件迟到窗口与分区回溯策略；
8. 时区、日期边界、跨日运输的业务日期归属；
9. 敏感字段哈希算法、盐管理和展示权限；
10. `dim_customer` 对货运企业客户与客运乘客的统一粒度是否保持可扩展。

本字典是设计初稿，不表示源库、表或约束已经创建。
