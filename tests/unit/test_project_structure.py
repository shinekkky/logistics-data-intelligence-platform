from __future__ import annotations

from pathlib import Path

import pytest

ROOT_FILES = (
    "README.md",
    "LICENSE",
    ".gitignore",
    ".env.example",
    "pyproject.toml",
)

REQUIRED_DIRECTORIES = (
    "docs",
    "config",
    "scripts",
    "data",
    "data/raw",
    "data/processed",
    "data/samples",
    "sql",
    "sql/source",
    "sql/ods",
    "sql/dim",
    "sql/dwd",
    "sql/dws",
    "sql/ads",
    "ingestion",
    "ingestion/batch",
    "ingestion/streaming",
    "warehouse",
    "warehouse/spark",
    "warehouse/hive",
    "warehouse/models",
    "streaming",
    "streaming/producers",
    "streaming/kafka",
    "streaming/flink",
    "quality",
    "quality/rules",
    "quality/checks",
    "quality/reports",
    "orchestration",
    "orchestration/dags",
    "ai_assistant",
    "ai_assistant/sql_assistant",
    "ai_assistant/rag",
    "ai_assistant/sql_review",
    "ai_assistant/quality_diagnosis",
    "ai_assistant/analysis",
    "ai_assistant/evaluation",
    "services",
    "services/api",
    "services/dashboard",
    "tests",
    "tests/unit",
    "tests/integration",
    "tests/e2e",
    "docker",
)


@pytest.mark.parametrize("relative_path", ROOT_FILES)
def test_required_root_file_exists(project_root: Path, relative_path: str) -> None:
    path = project_root / relative_path
    assert path.is_file(), f"Missing required root file: {relative_path}"


@pytest.mark.parametrize("relative_path", REQUIRED_DIRECTORIES)
def test_required_directory_exists_and_is_retained(project_root: Path, relative_path: str) -> None:
    path = project_root / relative_path
    assert path.is_dir(), f"Missing required directory: {relative_path}"
    assert any(path.iterdir()), f"Directory is empty and not retained: {relative_path}"


def test_planned_directories_have_scope_documentation(project_root: Path) -> None:
    documented_areas = (
        "config",
        "scripts",
        "sql",
        "ingestion",
        "warehouse",
        "streaming",
        "quality",
        "orchestration",
        "ai_assistant",
        "services",
        "docker",
    )
    for area in documented_areas:
        readme = project_root / area / "README.md"
        assert readme.is_file(), f"Missing scope README for planned area: {area}"
        assert "Status:" in readme.read_text(encoding="utf-8")


def test_data_directories_do_not_contain_committed_business_data(project_root: Path) -> None:
    forbidden_suffixes = {".parquet", ".csv", ".json", ".xlsx", ".sqlite", ".db"}
    for area in ("raw", "processed"):
        data_dir = project_root / "data" / area
        unexpected = [
            path.name
            for path in data_dir.iterdir()
            if path.suffix.lower() in forbidden_suffixes and path.name != ".gitkeep"
        ]
        assert not unexpected, f"Unexpected data files in data/{area}: {unexpected}"
