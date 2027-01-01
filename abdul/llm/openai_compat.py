"""OpenAI-compatible clients for llama.cpp and optional paid providers."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx

from abdul.llm.base import ChatMessage, LLMError, LLMResponse


class OpenAICompatClient:
    def __init__(
        self,
        *,
        provider: str,
        base_url: str,
        model: str,
        api_key: str = "local",
        timeout: float = 180.0,
        extra_headers: dict[str, str] | None = None,
    ):
        self.provider = provider
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout
        self.extra_headers = extra_headers or {}

    def health(self) -> dict:
        headers = {"Authorization": f"Bearer {self.api_key}", **self.extra_headers}
        try:
            r = httpx.get(f"{self.base_url}/models", headers=headers, timeout=5.0)
            ok = r.status_code < 500
            return {"ok": ok, "provider": self.provider, "model": self.model, "status_code": r.status_code}
        except Exception as exc:
            # llama.cpp may not expose /models; treat a live root as healthy enough
            try:
                r = httpx.get(self.base_url, timeout=3.0)
                return {"ok": r.status_code < 500, "provider": self.provider, "model": self.model}
            except Exception:
                return {"ok": False, "provider": self.provider, "error": str(exc)}

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **self.extra_headers,
        }
        payload = {
            "model": self.model,
            "messages": [m.as_dict() for m in messages],
            "temperature": temperature,
        }
        url = f"{self.base_url}/chat/completions"
        try:
            r = httpx.post(url, headers=headers, json=payload, timeout=self.timeout)
            r.raise_for_status()
        except Exception as exc:
            raise LLMError(f"{self.provider} request failed: {exc}") from exc
        data = r.json()
        try:
            content = data["choices"][0]["message"]["content"] or ""
        except Exception as exc:
            raise LLMError(f"{self.provider} returned an unexpected payload") from exc
        return LLMResponse(content=content.strip(), model=self.model, provider=self.provider, raw=data)

    def chat_stream(self, messages: list[ChatMessage], temperature: float = 0.2) -> Iterator[str]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **self.extra_headers,
        }
        payload = {
            "model": self.model,
            "messages": [m.as_dict() for m in messages],
            "temperature": temperature,
            "stream": True,
        }
        url = f"{self.base_url}/chat/completions"
        try:
            with httpx.stream("POST", url, headers=headers, json=payload, timeout=self.timeout) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line:
                        continue
                    if line.startswith("data:"):
                        line = line[5:].strip()
                    if line == "[DONE]":
                        break
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    try:
                        piece = data["choices"][0].get("delta", {}).get("content") or ""
                    except Exception:
                        piece = ""
                    if piece:
                        yield piece
        except Exception as exc:
            raise LLMError(f"{self.provider} stream failed: {exc}") from exc


class AnthropicClient:
    provider = "anthropic"

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.anthropic.com", timeout: float = 180.0):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health(self) -> dict:
        return {"ok": bool(self.api_key), "provider": self.provider, "model": self.model}

    def chat(self, messages: list[ChatMessage], temperature: float = 0.2) -> LLMResponse:
        system = "\n".join(m.content for m in messages if m.role == "system")
        converted = [{"role": m.role, "content": m.content} for m in messages if m.role in {"user", "assistant"}]
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 2048,
            "temperature": temperature,
            "system": system,
            "messages": converted,
        }
        try:
            r = httpx.post(f"{self.base_url}/v1/messages", headers=headers, json=payload, timeout=self.timeout)
            r.raise_for_status()
        except Exception as exc:
            raise LLMError(f"anthropic request failed: {exc}") from exc
        data = r.json()
        blocks = data.get("content") or []
        content = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        return LLMResponse(content=content.strip(), model=self.model, provider=self.provider, raw=data)

    def chat_stream(self, messages: list[ChatMessage], temperature: float = 0.2) -> Iterator[str]:
        content = self.chat(messages, temperature=temperature).content or ""
        step = 28
        for index in range(0, len(content), step):
            yield content[index : index + step]
