from __future__ import annotations

import re
from pathlib import Path

import pytest

CORE_DOCUMENTS = (
    "docs/architecture.md",
    "docs/business_requirements.md",
    "docs/data_dictionary.md",
    "docs/warehouse_design.md",
    "docs/technical_decisions.md",
    "docs/development_plan.md",
)

README_SECTIONS = (
    "Project Overview",
    "Business Background",
    "Core Capabilities",
    "System Architecture",
    "Technology Stack",
    "Business Domains",
    "Data Warehouse Architecture",
    "AI-assisted Data Development",
    "Project Structure",
    "Development Roadmap",
    "Quick Start",
    "Testing",
    "Performance Evaluation",
    "Project Limitations",
)

REQUIRED_SOURCE_TABLES = (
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
)

REQUIRED_DIMENSIONS = (
    "dim_date",
    "dim_city",
    "dim_station",
    "dim_route",
    "dim_vehicle",
    "dim_freight_customer",
    "dim_passenger",
    "dim_organization",
    "dim_driver",
)

REQUIRED_FACTS = (
    "dwd_freight_waybill_detail",
    "dwd_freight_tracking_event",
    "dwd_freight_order_detail",
    "dwd_passenger_ticket_detail",
    "dwd_passenger_checkin_detail",
)

REQUIRED_DWS_TABLES = (
    "dws_freight_daily",
    "dws_freight_route_daily",
    "dws_passenger_daily",
    "dws_passenger_schedule_daily",
)

REQUIRED_ADS_TABLES = (
    "ads_freight_overview",
    "ads_passenger_overview",
    "ads_route_operation",
    "ads_transport_exception",
    "ads_passenger_schedule_monitor",
)


def read_text(project_root: Path, relative_path: str) -> str:
    return (project_root / relative_path).read_text(encoding="utf-8")


@pytest.mark.parametrize("relative_path", CORE_DOCUMENTS)
def test_core_document_exists_and_has_content(project_root: Path, relative_path: str) -> None:
    path = project_root / relative_path
    assert path.is_file(), f"Missing core document: {relative_path}"
    content = path.read_text(encoding="utf-8").strip()
    assert len(content) > 1_000, f"Core document is too thin: {relative_path}"


def test_readme_has_all_required_sections(project_root: Path) -> None:
    readme = read_text(project_root, "README.md")
    heading_lines = [line.lower() for line in readme.splitlines() if line.startswith("## ")]
    for section in README_SECTIONS:
        assert any(section.lower() in heading for heading in heading_lines), (
            f"README section is missing: {section}"
        )


def test_readme_distinguishes_planned_from_implemented_work(project_root: Path) -> None:
    readme = read_text(project_root, "README.md")
    lower = readme.lower()
    assert "batch 0 complete" in lower
    assert "planned" in lower
    assert "not implemented" in lower
    assert "no business functionality is implemented" in lower
    assert "**not** claim production-scale" in lower


def test_warehouse_design_covers_five_layers(project_root: Path) -> None:
    design = read_text(project_root, "docs/warehouse_design.md")
    for layer in ("ODS", "DIM", "DWD", "DWS", "ADS"):
        assert layer in design, f"Warehouse layer is not documented: {layer}"


def test_architecture_covers_both_domains_and_batch_stream_paths(project_root: Path) -> None:
    architecture = read_text(project_root, "docs/architecture.md")
    requirements = read_text(project_root, "docs/business_requirements.md")
    for content in (architecture, requirements):
        assert "货运" in content
        assert "客运" in content
    assert "离线数据链路" in architecture
    assert "实时数据链路" in architecture
    assert "Kafka" in architecture
    assert "Flink" in architecture
    assert "Watermark" in architecture


def test_data_dictionary_covers_all_required_tables(project_root: Path) -> None:
    dictionary = read_text(project_root, "docs/data_dictionary.md")
    for table in (*REQUIRED_SOURCE_TABLES, *REQUIRED_DIMENSIONS):
        assert f"`{table}`" in dictionary, f"Data dictionary is missing: {table}"


def test_warehouse_design_defines_required_facts_aggregates_and_ads(
    project_root: Path,
) -> None:
    design = read_text(project_root, "docs/warehouse_design.md")
    for table in (*REQUIRED_FACTS, *REQUIRED_DWS_TABLES, *REQUIRED_ADS_TABLES):
        assert table in design, f"Warehouse design is missing: {table}"


def test_warehouse_design_has_explicit_grain_and_reload_rules(project_root: Path) -> None:
    design = read_text(project_root, "docs/warehouse_design.md")
    assert "粒度" in design
    assert "一行 = " in design
    assert "幂等" in design
    assert "分区" in design
    assert "SCD" in design
    assert "迟到" in design


def test_business_requirements_cover_state_and_edge_cases(project_root: Path) -> None:
    requirements = read_text(project_root, "docs/business_requirements.md")
    required_terms = (
        "一个订单可拆分为多个运单",
        "一个运单可以有多条轨迹",
        "订单可以取消",
        "运输异常",
        "迟到签收",
        "一个订单可购买多张票",
        "退票",
        "改签",
        "重复购票",
        "班次延误/取消",
        "状态机",
    )
    combined = requirements.replace(" ", "")
    normalized_terms = tuple(term.replace(" ", "") for term in required_terms)
    for term in normalized_terms:
        assert term in combined, f"Business requirement is missing: {term}"


def test_ai_modules_are_documented_with_planned_status(project_root: Path) -> None:
    architecture = read_text(project_root, "docs/architecture.md")
    development_plan = read_text(project_root, "docs/development_plan.md")
    modules = (
        "RAG",
        "Text-to-SQL",
        "SQL Review",
        "SQL Execution Validation",
        "AI Quality Diagnosis",
        "Automated Business Analysis",
    )
    for module in modules:
        assert module in architecture, f"AI architecture is missing: {module}"
    assert "Planned — Batch 8" in architecture
    assert "Planned — Batch 9" in architecture
    assert "Batch 8" in development_plan
    assert "Batch 9" in development_plan


def test_development_plan_lists_batches_zero_through_twelve(project_root: Path) -> None:
    plan = read_text(project_root, "docs/development_plan.md")
    for batch_number in range(13):
        assert f"Batch {batch_number}" in plan, f"Development plan is missing Batch {batch_number}"
    for field in (
        "目标",
        "输入依赖",
        "主要任务",
        "预计新增目录或文件",
        "测试要求",
        "验收标准",
        "交付成果",
    ):
        assert field in plan, f"Development plan field is missing: {field}"


def test_each_development_batch_documents_required_fields(project_root: Path) -> None:
    plan = read_text(project_root, "docs/development_plan.md")
    batch_sections = re.split(r"\n### Batch \d+", plan)[1:]
    assert len(batch_sections) == 13, "Expected one section for each Batch 0 through Batch 12"
    required_fields = (
        "目标",
        "输入依赖",
        "主要任务",
        "预计新增目录或文件",
        "测试要求",
        "验收标准",
        "交付成果",
    )
    for batch_number, section in enumerate(batch_sections):
        for field in required_fields:
            assert f"**{field}**" in section, (
                f"Batch {batch_number} is missing required field: {field}"
            )
