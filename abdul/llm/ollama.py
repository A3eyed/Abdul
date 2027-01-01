"""Ollama local inference client."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from abdul.llm.base import ChatMessage, LLMError, LLMResponse


class OllamaClient:
    provider = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float = 180.0):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def health(self) -> dict:
        try:
            r = httpx.get(f"{self.base_url}/api/tags", timeout=3.0)
            r.raise_for_status()
            models = [m.get("name") for m in r.json().get("models", [])]
            return {
                "ok": True,
                "provider": self.provider,
                "model": self.model,
                "models": models,
                "model_present": any(self.model == m or m.startswith(self.model) for m in models),
            }
        except Exception as exc:
            return {"ok": False, "provider": self.provider, "error": str(exc)}

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        payload = {
            "model": self.model,
            "messages": [m.as_dict() for m in messages],
            "stream": False,
            "options": {"temperature": temperature},
        }
        try:
            r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=self.timeout)
            r.raise_for_status()
        except Exception as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc
        data = r.json()
        content = (data.get("message") or {}).get("content") or data.get("response") or ""
        return LLMResponse(content=content.strip(), model=self.model, provider=self.provider, raw=data)

    def chat_stream(self, messages: list[ChatMessage], temperature: float = 0.2) -> Iterator[str]:
        payload = {
            "model": self.model,
            "messages": [m.as_dict() for m in messages],
            "stream": True,
            "options": {"temperature": temperature},
        }
        try:
            with httpx.stream("POST", f"{self.base_url}/api/chat", json=payload, timeout=self.timeout) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    piece = (data.get("message") or {}).get("content") or data.get("response") or ""
                    if piece:
                        yield piece
                    if data.get("done"):
                        break
        except Exception as exc:
            raise LLMError(f"Ollama stream failed: {exc}") from exc
