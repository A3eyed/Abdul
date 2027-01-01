"""LLM client interface."""

from __future__ import annotations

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
