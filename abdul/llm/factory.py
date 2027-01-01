"""Build the configured LLM client. Paid providers stay off unless explicitly enabled."""

from __future__ import annotations

from abdul.config import Settings
from abdul.llm.base import LLMClient, LLMError
from abdul.llm.mock import MockLLM
from abdul.llm.ollama import OllamaClient
from abdul.llm.openai_compat import AnthropicClient, OpenAICompatClient

PAID_PROVIDERS = {"openai", "grok", "anthropic"}


def build_llm(settings: Settings, override: LLMClient | None = None) -> LLMClient:
    if override is not None:
        return override
    provider = settings.provider
    if provider == "mock":
        return MockLLM(model=settings.model or "mock")
    if provider == "ollama":
        return OllamaClient(settings.ollama_base_url, settings.model, settings.request_timeout)
    if provider in {"llamacpp", "llama.cpp", "llama"}:
        return OpenAICompatClient(
            provider="llamacpp",
            base_url=settings.llamacpp_base_url.rstrip("/") + "/v1"
            if not settings.llamacpp_base_url.rstrip("/").endswith("/v1")
            else settings.llamacpp_base_url,
            model=settings.model,
            api_key="local",
            timeout=settings.request_timeout,
        )
    if provider in PAID_PROVIDERS:
        return _build_paid(settings, provider)
    raise LLMError(f"Unknown provider '{provider}'. Use ollama, llamacpp, mock, or an optional paid plugin.")


def _build_paid(settings: Settings, provider: str) -> LLMClient:
    cfg = {
        "openai": settings.paid_openai,
        "grok": settings.paid_grok,
        "anthropic": settings.paid_anthropic,
    }[provider]
    if not cfg.enabled:
        raise LLMError(
            f"Paid provider '{provider}' is installed as an optional plugin and is off by default. "
            f"Set ABDUL_ENABLE_{provider.upper()}=true and ABDUL_PROVIDER={provider} to use it."
        )
    if not cfg.api_key:
        raise LLMError(f"Paid provider '{provider}' is enabled but no API key is set.")
    if provider == "anthropic":
        return AnthropicClient(cfg.api_key, cfg.model or settings.model, cfg.base_url, settings.request_timeout)
    return OpenAICompatClient(
        provider=provider,
        base_url=cfg.base_url,
        model=cfg.model or settings.model,
        api_key=cfg.api_key,
        timeout=settings.request_timeout,
    )
