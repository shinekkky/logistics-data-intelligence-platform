from __future__ import annotations

import re
import tomllib
from pathlib import Path

import pytest

REQUIRED_ENV_KEYS = {
    "DATABASE_URL",
    "LLM_API_KEY",
    "MYSQL_HOST",
    "MYSQL_PORT",
    "KAFKA_BOOTSTRAP_SERVERS",
    "HIVE_METASTORE_URI",
    "HDFS_NAMENODE_URI",
}

REQUIRED_GITIGNORE_PATTERNS = {
    ".env",
    "__pycache__/",
    ".pytest_cache/",
    ".venv/",
    ".idea/",
    ".vscode/",
    "data/raw/*",
    "data/processed/*",
    "*.log",
    "*.parquet",
}

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{10,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
)


def read_text(project_root: Path, relative_path: str) -> str:
    return (project_root / relative_path).read_text(encoding="utf-8")


def test_env_example_contains_only_placeholders(project_root: Path) -> None:
    env_example = read_text(project_root, ".env.example")
    assignments: dict[str, str] = {}

    for line_number, raw_line in enumerate(env_example.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        assert "=" in line, f"Invalid .env.example line {line_number}: {raw_line!r}"
        key, _, value = line.partition("=")
        key = key.strip()
        assert re.fullmatch(r"[A-Z][A-Z0-9_]*", key), f"Invalid environment key: {key!r}"
        assignments[key] = value.strip()

    assert assignments, ".env.example must contain placeholder variables"
    missing = REQUIRED_ENV_KEYS.difference(assignments)
    assert not missing, f"Missing required environment placeholders: {sorted(missing)}"

    non_empty = {key: value for key, value in assignments.items() if value}
    assert not non_empty, f".env.example must only contain blank placeholders: {non_empty}"


def test_env_example_does_not_contain_secret_material(project_root: Path) -> None:
    env_example = read_text(project_root, ".env.example")
    for pattern in SECRET_PATTERNS:
        assert pattern.search(env_example) is None, f"Secret-like value found: {pattern.pattern}"


def test_local_env_file_is_not_committed(project_root: Path) -> None:
    assert (project_root / ".env.example").is_file()
    assert not (project_root / ".env").exists(), "A local .env file must not exist in the repo"


@pytest.mark.parametrize("pattern", sorted(REQUIRED_GITIGNORE_PATTERNS))
def test_gitignore_contains_required_rules(project_root: Path, pattern: str) -> None:
    gitignore = read_text(project_root, ".gitignore")
    lines = {line.strip() for line in gitignore.splitlines() if line.strip()}
    assert pattern in lines, f".gitignore is missing rule: {pattern}"


def test_gitignore_keeps_placeholder_files_but_excludes_data(project_root: Path) -> None:
    gitignore = read_text(project_root, ".gitignore")
    assert "!data/raw/.gitkeep" in gitignore
    assert "!data/processed/.gitkeep" in gitignore
    assert "!data/samples/.gitkeep" in gitignore
    assert "!.env.example" in gitignore


def test_pyproject_declares_python_and_tooling(project_root: Path) -> None:
    config = tomllib.loads(read_text(project_root, "pyproject.toml"))
    project = config["project"]
    assert project["name"] == "logistics-data-intelligence-platform"
    assert project["requires-python"] == ">=3.11"
    assert project["version"] == "0.0.0"
    assert project["readme"] == "README.md"
    assert project["dependencies"] == []

    optional = project["optional-dependencies"]
    assert any(dependency.startswith("pytest") for dependency in optional["dev"])
    assert any(dependency.startswith("ruff") for dependency in optional["dev"])

    pytest_config = config["tool"]["pytest"]["ini_options"]
    assert pytest_config["testpaths"] == ["tests"]
    assert "integration" in pytest_config["markers"][0]
    assert "e2e" in pytest_config["markers"][1]

    ruff_config = config["tool"]["ruff"]
    assert ruff_config["line-length"] == 100
    assert ruff_config["target-version"] == "py311"


def test_no_large_committed_files(project_root: Path) -> None:
    ignored_parts = {".git", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    oversized = []
    for path in project_root.rglob("*"):
        if not path.is_file() or ignored_parts.intersection(path.parts):
            continue
        if path.stat().st_size > 1_000_000:
            oversized.append(str(path.relative_to(project_root)))
    assert not oversized, f"Files larger than 1 MB should not be committed: {oversized}"
