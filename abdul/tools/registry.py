"""Assemble the default tool registry."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from abdul.config import Settings
from abdul.memory.store import MemoryStore
from abdul.tools.base import Tool
from abdul.tools.code import run_python, run_shell
from abdul.tools.files import FileTools
from abdul.tools.github import GitHubTools
from abdul.tools.web import fetch_url, web_search


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def summaries(self) -> list[str]:
        return [tool.summary() for tool in self._tools.values()]

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        tool = self.get(name)
        if not tool:
            return {"error": f"Unknown tool: {name}"}
        try:
            result = tool.handler(**(arguments or {}))
        except TypeError as exc:
            return {"error": f"Invalid arguments for {name}: {exc}"}
        except Exception as exc:
            return {"error": str(exc)}
        if isinstance(result, dict):
            return result
        return {"result": result}

    def call_json(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        return json.dumps(self.call(name, arguments), ensure_ascii=False)[:12000]


def build_registry(settings: Settings, memory: MemoryStore) -> ToolRegistry:
    files = FileTools([settings.workspace, Path.home(), Path(settings.data_dir)])
    github = GitHubTools(settings.github_token, settings.github_owner, settings.github_repo)
    registry = ToolRegistry()

    registry.register(
        Tool(
            "web_search",
            "Search the public web with DuckDuckGo or SearXNG.",
            {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}},
            lambda query, limit=5: web_search(query, limit=limit, searxng_url=settings.searxng_url)
            if settings.enable_web_search
            else {"error": "Web search is disabled"},
        )
    )
    registry.register(
        Tool(
            "fetch_url",
            "Fetch a web page and return text.",
            {"type": "object", "properties": {"url": {"type": "string"}}},
            lambda url: fetch_url(url),
        )
    )
    registry.register(
        Tool(
            "read_file",
            "Read a UTF-8 text file from the workspace or home directory.",
            {"type": "object", "properties": {"path": {"type": "string"}}},
            files.read_file,
        )
    )
    registry.register(
        Tool(
            "write_file",
            "Write a UTF-8 text file in the workspace or home directory.",
            {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}},
            files.write_file,
        )
    )
    registry.register(
        Tool(
            "list_dir",
            "List files in a directory.",
            {"type": "object", "properties": {"path": {"type": "string"}}},
            files.list_dir,
        )
    )
    registry.register(
        Tool(
            "run_python",
            "Execute a short Python snippet and return stdout/stderr.",
            {"type": "object", "properties": {"code": {"type": "string"}, "timeout": {"type": "integer"}}},
            lambda code, timeout=20: run_python(code, timeout=timeout, cwd=str(settings.workspace)),
        )
    )
    registry.register(
        Tool(
            "run_shell",
            "Run a shell command in the workspace.",
            {"type": "object", "properties": {"command": {"type": "string"}, "timeout": {"type": "integer"}}},
            lambda command, timeout=30: run_shell(
                command, timeout=timeout, cwd=str(settings.workspace), enabled=settings.enable_shell
            ),
        )
    )
    registry.register(
        Tool(
            "remember",
            "Store a fact in persistent memory.",
            {"type": "object", "properties": {"value": {"type": "string"}, "key": {"type": "string"}}},
            lambda value, key=None: memory.remember(value, key=key, source="tool"),
        )
    )
    registry.register(
        Tool(
            "recall",
            "Search persistent memory.",
            {"type": "object", "properties": {"query": {"type": "string"}}},
            lambda query="": {"facts": memory.recall(query)},
        )
    )
    registry.register(
        Tool(
            "add_reminder",
            "Create a reminder. due_at is optional ISO-8601.",
            {"type": "object", "properties": {"text": {"type": "string"}, "due_at": {"type": "string"}}},
            lambda text, due_at=None: memory.add_reminder(text, due_at),
        )
    )
    registry.register(
        Tool(
            "github_search",
            "Search public GitHub repositories.",
            {"type": "object", "properties": {"query": {"type": "string"}}},
            github.search_repos,
        )
    )
    registry.register(
        Tool(
            "github_read",
            "Read a file or directory from a GitHub repository (owner/name).",
            {
                "type": "object",
                "properties": {"repo": {"type": "string"}, "path": {"type": "string"}, "ref": {"type": "string"}},
            },
            lambda repo, path, ref=None: github.read_file(repo, path, ref),
        )
    )
    registry.register(
        Tool(
            "github_issues",
            "List issues for a GitHub repository.",
            {"type": "object", "properties": {"repo": {"type": "string"}, "state": {"type": "string"}}},
            lambda repo=None, state="open": github.list_issues(repo, state=state),
        )
    )
    return registry
