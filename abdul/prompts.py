"""Prompt helpers."""

from __future__ import annotations

from abdul.paths import personality_path

TOOL_PROTOCOL = """
You can use tools. When you need a tool, reply with ONLY a JSON object:
{"tool": "<tool_name>", "arguments": { ... }}

When you are ready to answer the user, reply with ONLY a JSON object:
{"final": "<your answer>"}

You may also answer in plain text if no tool is needed.
Never wrap the JSON in markdown fences.
""".strip()


def load_personality() -> str:
    path = personality_path()
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return "You are Abdul, a local personal AI assistant."


def build_system_prompt(tool_summaries: list[str], memory_block: str) -> str:
    parts = [load_personality(), "", TOOL_PROTOCOL, "", "Available tools:"]
    parts.extend(f"- {line}" for line in tool_summaries)
    if memory_block.strip():
        parts.extend(["", "Persistent memory:", memory_block.strip()])
    return "\n".join(parts)
