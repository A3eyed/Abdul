from abdul.config import load_settings
from abdul.llm.factory import build_llm
from abdul.llm.base import LLMError
import pytest


def test_defaults_do_not_require_paid_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("ABDUL_PROVIDER", "ollama")
    settings = load_settings()
    assert settings.provider == "ollama"
    assert settings.paid_openai.enabled is False
    assert settings.paid_grok.enabled is False
    assert settings.paid_anthropic.enabled is False
    assert settings.evolution.auto_merge is True
    llm = build_llm(settings)
    assert llm.provider == "ollama"


def test_paid_provider_off_by_default(monkeypatch):
    monkeypatch.setenv("ABDUL_PROVIDER", "grok")
    monkeypatch.setenv("ABDUL_ENABLE_GROK", "false")
    monkeypatch.setenv("XAI_API_KEY", "sk-test")
    settings = load_settings()
    with pytest.raises(LLMError, match="off by default"):
        build_llm(settings)
