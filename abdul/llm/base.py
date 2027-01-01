"""LLM client interface."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Protocol


class LLMError(RuntimeError):
    pass


@dataclass
class ChatMessage:
    role: str
    content: str
    name: str | None = None

    def as_dict(self) -> dict[str, str]:
        data = {"role": self.role, "content": self.content}
        if self.name:
            data["name"] = self.name
        return data


@dataclass
class LLMResponse:
    content: str
    model: str
    provider: str
    raw: dict = field(default_factory=dict)


class LLMClient(Protocol):
    provider: str
    model: str

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse: ...

    def health(self) -> dict: ...


def iter_chat_tokens(llm: LLMClient, messages: list[ChatMessage], temperature: float = 0.2) -> Iterator[str]:
    """Yield reply text as it arrives. Falls back to a single chat() call."""
    stream = getattr(llm, "chat_stream", None)
    if callable(stream):
        yield from stream(messages, temperature=temperature)
        return
    response = llm.chat(messages, temperature=temperature)
    text = response.content or ""
    step = 28
    if not text:
        return
    for index in range(0, len(text), step):
        yield text[index : index + step]
