"""Agent loop: memory + local LLM + tools."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from abdul.config import Settings, load_settings
from abdul.llm.base import ChatMessage, LLMClient, iter_chat_tokens
from abdul.llm.factory import build_llm
from abdul.memory.store import MemoryStore
from abdul.prompts import build_system_prompt
from abdul.tools.registry import ToolRegistry, build_registry

JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass
class AgentResult:
    reply: str
    session_id: str
    model: str
    provider: str
    tool_trace: list[dict[str, Any]] = field(default_factory=list)


def _extract_json(text: str) -> dict[str, Any] | None:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?", "", raw).strip()
        raw = re.sub(r"```$", "", raw).strip()
    candidates = [raw]
    match = JSON_RE.search(raw)
    if match:
        candidates.append(match.group(0))
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            return data
    return None


def _chunks(text: str, size: int) -> Iterator[str]:
    if not text:
        return
    for index in range(0, len(text), size):
        yield text[index : index + size]


def _fallback_from_trace(message: str, trace: list[dict[str, Any]]) -> str:
    if any(step.get("tool") == "remember" for step in trace):
        return "I saved that to memory."
    if trace:
        last = trace[-1]
        return f"I used {last.get('tool')} and got: {json.dumps(last.get('result'), ensure_ascii=False)[:500]}"
    return f"I could not finish that request: {message[:200]}"


def _maybe_autoremember(memory: MemoryStore, user_text: str) -> None:
    lowered = user_text.lower().strip()
    prefixes = ("remember that ", "remember: ", "please remember ", "my name is ")
    for prefix in prefixes:
        if lowered.startswith(prefix):
            memory.remember(user_text.strip(), key="user_note", source="chat")
            return
    if "remember that" in lowered:
        memory.remember(user_text.strip(), key="user_note", source="chat")


class Agent:
    def __init__(
        self,
        settings: Settings | None = None,
        llm: LLMClient | None = None,
        memory: MemoryStore | None = None,
        tools: ToolRegistry | None = None,
    ):
        self.settings = settings or load_settings()
        self.llm = build_llm(self.settings, override=llm)
        self.memory = memory or MemoryStore(self.settings.db_path)
        self.tools = tools or build_registry(self.settings, self.memory)

    def chat(self, message: str, session_id: str = "default") -> AgentResult:
        done: dict[str, Any] | None = None
        for event in self.chat_events(message, session_id=session_id):
            if event.get("event") == "done":
                done = event
        if not done:
            return AgentResult(
                reply="I could not produce a reply.",
                session_id=session_id,
                model=getattr(self.llm, "model", self.settings.model),
                provider=getattr(self.llm, "provider", self.settings.provider),
            )
        return AgentResult(
            reply=str(done.get("reply") or ""),
            session_id=str(done.get("session_id") or session_id),
            model=str(done.get("model") or getattr(self.llm, "model", self.settings.model)),
            provider=str(done.get("provider") or getattr(self.llm, "provider", self.settings.provider)),
            tool_trace=list(done.get("tools") or []),
        )

    def chat_events(self, message: str, session_id: str = "default") -> Iterator[dict[str, Any]]:
        model = getattr(self.llm, "model", self.settings.model)
        provider = getattr(self.llm, "provider", self.settings.provider)
        message = (message or "").strip()
        if not message:
            reply = "Say something and I will help."
            yield {"event": "token", "text": reply}
            yield {
                "event": "done",
                "reply": reply,
                "session_id": session_id,
                "model": model,
                "provider": provider,
                "tools": [],
            }
            return

        yield {"event": "status", "state": "thinking"}
        self.memory.ensure_session(session_id)
        _maybe_autoremember(self.memory, message)
        history = self.memory.get_messages(session_id, limit=24)
        system = build_system_prompt(self.tools.summaries(), self.memory.memory_block(message))
        messages = [ChatMessage("system", system)]
        for item in history:
            if item["role"] in {"user", "assistant"}:
                messages.append(ChatMessage(item["role"], item["content"]))
        messages.append(ChatMessage("user", message))
        self.memory.add_message(session_id, "user", message)

        trace: list[dict[str, Any]] = []
        reply = ""
        seen_calls: set[str] = set()
        for _ in range(self.settings.max_tool_rounds):
            buffer = ""
            live_prose = False
            decided = False
            for delta in iter_chat_tokens(self.llm, messages):
                if not delta:
                    continue
                buffer += delta
                yield {"event": "pulse", "chars": len(delta)}
                stripped = buffer.lstrip()
                if not decided and stripped:
                    decided = True
                    live_prose = not (stripped.startswith("{") or stripped.startswith("```"))
                if live_prose:
                    yield {"event": "token", "text": delta}
            content = buffer.strip()
            parsed = _extract_json(content)
            if parsed and parsed.get("tool"):
                name = str(parsed.get("tool"))
                arguments = parsed.get("arguments") or {}
                if not isinstance(arguments, dict):
                    arguments = {"value": arguments}
                signature = json.dumps({"tool": name, "arguments": arguments}, sort_keys=True)
                if signature in seen_calls:
                    messages.append(ChatMessage("assistant", content))
                    messages.append(
                        ChatMessage(
                            "user",
                            'You already received that tool result. Reply with {"final": "<answer>"} now.',
                        )
                    )
                    continue
                seen_calls.add(signature)
                yield {"event": "status", "state": "thinking", "detail": f"Calling {name}"}
                yield {"event": "tool", "phase": "start", "tool": name, "arguments": arguments}
                result = self.tools.call(name, arguments)
                step = {"tool": name, "arguments": arguments, "result": result}
                trace.append(step)
                yield {"event": "tool", "phase": "result", **step}
                messages.append(ChatMessage("assistant", content))
                messages.append(
                    ChatMessage(
                        "user",
                        f"Tool {name} returned:\n{json.dumps(result, ensure_ascii=False)[:8000]}\n"
                        'If you can answer the user now, reply with {"final": "<answer>"}.',
                    )
                )
                continue
            if parsed and "final" in parsed:
                reply = str(parsed.get("final") or "").strip()
            else:
                reply = content
            if reply and not live_prose:
                yield {"event": "status", "state": "speaking"}
                for chunk in _chunks(reply, 22):
                    yield {"event": "token", "text": chunk}
                    yield {"event": "pulse", "chars": len(chunk)}
            elif reply:
                yield {"event": "status", "state": "speaking"}
            break
        else:
            reply = _fallback_from_trace(message, trace)
            yield {"event": "status", "state": "speaking"}
            for chunk in _chunks(reply, 22):
                yield {"event": "token", "text": chunk}

        if not reply:
            reply = "I could not produce a reply."
            yield {"event": "token", "text": reply}
        self.memory.add_message(session_id, "assistant", reply)
        yield {
            "event": "done",
            "reply": reply,
            "session_id": session_id,
            "model": model,
            "provider": provider,
            "tools": trace,
        }

    def tick(self) -> dict[str, Any]:
        due = self.memory.due_reminders()
        return {"due_reminders": due, "count": len(due)}
