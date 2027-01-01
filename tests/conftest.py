from __future__ import annotations

from pathlib import Path

import pytest

from abdul.config import Settings
from abdul.llm.mock import MockLLM
from abdul.memory.store import MemoryStore


@pytest.fixture
def tmp_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.setenv("ABDUL_ROOT", str(Path(__file__).resolve().parents[1]))
    monkeypatch.setenv("ABDUL_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ABDUL_PROVIDER", "mock")
    monkeypatch.setenv("ABDUL_WORKSPACE", str(tmp_path / "workspace"))
    (tmp_path / "workspace").mkdir()
    settings = Settings(
        provider="mock",
        model="mock",
        data_dir=tmp_path / "data",
        workspace=tmp_path / "workspace",
        enable_shell=True,
        enable_web_search=True,
    )
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    return settings


@pytest.fixture
def memory(tmp_settings: Settings) -> MemoryStore:
    return MemoryStore(tmp_settings.db_path)


@pytest.fixture
def mock_llm() -> MockLLM:
    return MockLLM()
