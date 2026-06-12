"""Shared pytest fixtures for DeepFlow tests."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Ensure src/ is importable without PYTHONPATH
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))


@pytest.fixture
def tmp_db(tmp_path: Path) -> str:
    """Return a path to a temporary SQLite database."""
    return str(tmp_path / "test.db")


@pytest.fixture
def sample_contract() -> "deepflow.Contract":
    """A ready-to-use sample contract."""
    from deepflow import Contract
    return Contract(
        name="sample",
        schema={"text": "str", "score": "float"},
    )
