from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Return the repository root independent of the current working directory."""
    return Path(__file__).resolve().parents[1]
