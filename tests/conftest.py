"""Shared fixtures: every test runs on a fresh copy of a fixture base, never on real notes."""

import shutil
from datetime import date
from pathlib import Path

import pytest

import kb

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def make_kb(tmp_path, monkeypatch):
    """Point kb at a temporary copy of a fixture base; None gives a base that does not exist yet."""

    def make(fixture: str | None) -> Path:
        base = tmp_path / "kb"
        if fixture:
            shutil.copytree(FIXTURES / fixture, base)
        monkeypatch.setattr(kb, "KB_DIR", base)
        return base

    return make


@pytest.fixture
def en_kb(make_kb) -> Path:
    """English base with one topic, docker, and sections 01 and 02."""
    return make_kb("en-kb")


@pytest.fixture
def pt_kb(make_kb) -> Path:
    """Portuguese base with one topic, git, and section 01."""
    return make_kb("pt-kb")


@pytest.fixture
def today() -> str:
    return date.today().isoformat()


@pytest.fixture
def anyio_backend():
    return "asyncio"
