"""Batch 0.1 documentation consistency tests for the source data model refinement.

These tests validate structural rules of the refined model documentation:
source-master separation, FK resolution, composite uniqueness, seat allocation,
ticket lifecycle, SCD2 conventions, and cash/revenue terminology.
"""

from __future__ import annotations

import re
from pathlib import Path

DICTIONARY = "docs/data_dictionary.md"
REQUIREMENTS = "docs/business_requirements.md"
WAREHOUSE = "docs/warehouse_design.md"

SOURCE_ENTITY_NAMES = frozenset(
    {
        # source master data
        "source_city",
        "source_organization",
        # freight
        "freight_customer",
        "freight_order",
        "freight_order_detail",
        "freight_waybill",
        "freight_vehicle",
        "freight_driver",
        "freight_route",
        "freight_tracking",
        "freight_payment",
        "freight_exception",
        # passenger
        "passenger_info",
        "passenger_order",
        "passenger_ticket",
        "passenger_schedule",
        "passenger_route",
        "passenger_station",
        "passenger_checkin",
        "passenger_refund",
        "passenger_change",
        "passenger_vehicle",
        "passenger_seat_allocation",
    }
)


def read_text(project_root: Path, relative_path: str) -> str:
    return (project_root / relative_path).read_text(encoding="utf-8")


def source_area(dictionary: str) -> str:
    """Return the master + freight + passenger source sections of the dictionary."""
    start = dictionary.index("## 3. ")
    end = dictionary.index("## 6. ")
    return dictionary[start:end]


def table_section(document: str, table_name: str) -> str:
    """Return the documentation block of one `### x.y `table`` heading."""
    blocks = re.split(r"\n### [\d.]+ ", document)
    for block in blocks:
        if block.lstrip().startswith(table_name):
            return block
    raise AssertionError(f"Section for {table_name} not found")


def test_source_tables_do_not_reference_warehouse_layers(project_root: Path) -> None:
    area = source_area(read_text(project_root, DICTIONARY))
    for warehouse_prefix in ("dim_", "ods_", "dwd_", "dws_", "ads_"):
        assert warehouse_prefix not in area, (
            f"Source sections must not reference warehouse objects: {warehouse_prefix}"
        )


def test_source_master_entities_documented(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    for heading in ("### 3.1 `source_city`", "### 3.2 `source_organization`"):
        assert heading in dictionary, f"Missing source master heading: {heading}"
    for name in ("`source_city`", "`source_organization`"):
        section = table_section(dictionary, name)
        assert "粒度：" in section and "主键：" in section


def test_all_source_fk_references_resolve_to_source_entities(project_root: Path) -> None:
    area = source_area(read_text(project_root, DICTIONARY))
    references = re.findall(r"引用\s*`([a-z0-9_]+)`", area)
    assert len(references) >= 25, "Expected explicit FK targets across source tables"
    unknown = sorted(set(references) - SOURCE_ENTITY_NAMES)
    assert not unknown, f"FK references outside declared source entities: {unknown}"


def test_every_source_table_declares_grain_and_primary_key(project_root: Path) -> None:
    area = source_area(read_text(project_root, DICTIONARY))
    blocks = re.split(r"\n### [\d.]+ ", area)[1:]
    assert len(blocks) == 23, f"Expected 23 source table sections, found {len(blocks)}"
    for block in blocks:
        assert "粒度：" in block, f"Missing grain declaration in section: {block[:40]!r}"
        assert "主键：" in block, f"Missing primary key declaration: {block[:40]!r}"


def test_freight_order_detail_composite_unique_key(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    assert "UNIQUE (`order_id`, `line_no`)" in dictionary
    detail = table_section(dictionary, "`freight_order_detail`")
    line_rows = [line for line in detail.splitlines() if line.startswith("| `line_no` |")]
    assert line_rows, "line_no field row missing"
    assert "| NK |" in line_rows[0], "line_no must be a composite natural key, not global UK"
    assert "| UK |" not in line_rows[0], "line_no must not be declared globally unique"


def test_payment_channel_transaction_uniqueness(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    assert "UNIQUE (`payment_channel`, `channel_transaction_id`)" in dictionary
    payment = table_section(dictionary, "`freight_payment`")
    assert "`PAYMENT/REFUND/ADJUSTMENT/REVERSAL`" in payment
    assert "REVERSAL" in payment and "冲正" in payment
    assert "NULL" in payment, "Nullable channel transaction policy must be documented"


def test_nullable_unique_policy_is_documented(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    assert "可空唯一列的 MySQL 8 行为" in dictionary
    assert "唯一索引中多个 `NULL` 值互不冲突" in dictionary
    assert "可空唯一列策略汇总" in dictionary


def test_passenger_seat_allocation_design(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    seat = table_section(dictionary, "`passenger_seat_allocation`")
    for marker in ("active_seat_key", "生成列", "UNIQUE", "released_at", "RELEASED"):
        assert marker in seat, f"Seat allocation design is missing: {marker}"

    requirements = read_text(project_root, REQUIREMENTS)
    assert "### 5.9 客运座位分配规则" in requirements
    assert "释放" in requirements
    assert "不删除历史" in requirements


def test_ticket_lifecycle_transition_matrix(project_root: Path) -> None:
    requirements = read_text(project_root, REQUIREMENTS)
    assert "车票状态迁移矩阵" in requirements
    states = (
        "CREATED",
        "ISSUED",
        "CHECKED_IN",
        "USED",
        "REFUND_PENDING",
        "REFUNDED",
        "CHANGE_PENDING",
        "CHANGED",
        "CANCELLED",
        "EXPIRED",
    )
    for state in states:
        assert f"`{state}`" in requirements, f"Ticket state missing: {state}"

    matrix_start = requirements.index("车票状态迁移矩阵")
    matrix_area = requirements[matrix_start:]
    matrix_rows = [line for line in matrix_area.splitlines() if line.startswith("| `")]
    assert len(matrix_rows) >= 10, "Transition matrix must define at least 10 transitions"


def test_customer_dimension_split(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    assert "### 6.6 `dim_freight_customer`" in dictionary
    assert "### 6.7 `dim_passenger`" in dictionary
    assert "一行一个货运客户" in dictionary
    assert "一行一名乘客" in dictionary

    # The decision history in technical_decisions.md may mention the retired name;
    # all living model documents must not.
    for doc in (DICTIONARY, WAREHOUSE, REQUIREMENTS, "README.md"):
        text = read_text(project_root, doc)
        assert "dim_customer" not in text, f"Retired shared customer dimension still in {doc}"


def test_source_id_vs_surrogate_key_distinction(project_root: Path) -> None:
    warehouse = read_text(project_root, WAREHOUSE)
    assert "源 ID 是操作型标识" in warehouse
    assert "仓库代理键" in warehouse
    assert "不得假设相等" in warehouse
    assert "DWD 及以上只保存代理键" in warehouse


def test_scd2_half_open_interval_conventions(project_root: Path) -> None:
    warehouse = read_text(project_root, WAREHOUSE)
    assert "[effective_from, effective_to)" in warehouse
    assert "统一使用 `NULL` 表示当前版本" in warehouse
    assert "不得重叠" in warehouse
    assert "迟到变更纠正策略" in warehouse


def test_revenue_and_cash_flow_not_conflated(project_root: Path) -> None:
    warehouse = read_text(project_root, WAREHOUSE)
    assert "不是会计收入" in warehouse
    assert "净现金" in warehouse
    for date_concept in ("订单创建日", "支付成功日", "退款完成日", "改签完成日"):
        assert date_concept in warehouse, f"Cash date concept missing: {date_concept}"
    assert "`revenue`" in warehouse, "Naming prohibition for revenue must be explicit"


def test_seat_allocation_transaction_flow_documented(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    assert "座位分配事务流程" in dictionary
    for step_marker in ("BEGIN", "FOR UPDATE", "COMMIT", "ROLLBACK"):
        assert step_marker in dictionary, f"Transaction step missing: {step_marker}"


def test_mysql8_invariant_enforcement_owners(project_root: Path) -> None:
    dictionary = read_text(project_root, DICTIONARY)
    assert "业务不变量与执行主体矩阵" in dictionary
    for owner in ("数据库", "应用", "质量"):
        assert owner in dictionary, f"Enforcement owner missing: {owner}"
