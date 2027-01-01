"""Deterministic mock LLM for tests and dry-runs without a local model."""

from __future__ import annotations

from collections.abc import Callable, Iterator

from abdul.llm.base import ChatMessage, LLMResponse


class MockLLM:
    provider = "mock"

    def __init__(self, model: str = "mock", script: list[str] | None = None, handler: Callable[[list[ChatMessage]], str] | None = None):
        self.model = model
        self.script = list(script or [])
        self.handler = handler
        self.calls: list[list[ChatMessage]] = []

    def health(self) -> dict:
        return {"ok": True, "provider": self.provider, "model": self.model}

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        self.calls.append(list(messages))
        if self.handler:
            content = self.handler(messages)
        elif self.script:
            content = self.script.pop(0)
        else:
            last = next((m.content for m in reversed(messages) if m.role == "user"), "")
            if "self-improvement planner" in " ".join(m.content for m in messages) or "propose a SMALL" in last:
                content = (
                    '{"summary": "Document the local mock provider", "rationale": "Keep setup notes accurate", '
                    '"studied": ["README.md"], "changes": []}'
                )
            else:
                content = f'{{"final": "Mock reply to: {last[:200]}"}}'
        return LLMResponse(content=content, model=self.model, provider=self.provider)

    def chat_stream(self, messages: list[ChatMessage], temperature: float = 0.2) -> Iterator[str]:
        content = self.chat(messages, temperature=temperature).content or ""
        step = 18
        for index in range(0, len(content), step):
            yield content[index : index + step]
