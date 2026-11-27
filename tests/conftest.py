from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def read_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture
def sloppy_text() -> str:
    return read_fixture("sloppy.md")


@pytest.fixture
def clean_text() -> str:
    return read_fixture("clean.md")


@pytest.fixture
def uniform_text() -> str:
    return read_fixture("uniform.md")


@pytest.fixture(autouse=True)
def _isolate_from_user_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run every test from an empty directory so no stray config file is picked up."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
