"""Apply and validate proposed file changes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

ALLOWED_PREFIXES = (
    "abdul/",
    "tests/",
    "personality/",
    "docs/",
    "scripts/",
    "README.md",
    "ARCHITECTURE.md",
    "config.example.yaml",
    ".env.example",
)
BLOCKED_NAMES = {".env", ".git", "data"}


def is_allowed_path(rel: str) -> bool:
    path = rel.replace("\\", "/").lstrip("./")
    if path.startswith("/") or ".." in Path(path).parts:
        return False
    if any(part in BLOCKED_NAMES or part.startswith(".env") for part in Path(path).parts):
        return False
    return path in ALLOWED_PREFIXES or any(path.startswith(prefix) for prefix in ALLOWED_PREFIXES if prefix.endswith("/"))


def apply_changes(root: Path, changes: list[dict[str, Any]], max_files: int, max_lines: int) -> dict[str, Any]:
    if len(changes) > max_files:
        return {"ok": False, "error": f"Too many files ({len(changes)} > {max_files})"}
    applied: list[str] = []
    changed_lines = 0
    snapshots: dict[str, str | None] = {}
    try:
        for change in changes:
            rel = str(change.get("path") or "").replace("\\", "/")
            if not is_allowed_path(rel):
                raise ValueError(f"Path not allowed: {rel}")
            target = (root / rel).resolve()
            if root.resolve() not in target.parents and target != root.resolve():
                raise ValueError(f"Path escapes repo: {rel}")
            original = target.read_text(encoding="utf-8") if target.exists() else None
            snapshots[rel] = original
            action = (change.get("action") or "replace").lower()
            if action == "search_replace":
                if original is None:
                    raise ValueError(f"Cannot search_replace missing file {rel}")
                old = change.get("old")
                new = change.get("new")
                if not isinstance(old, str) or not isinstance(new, str):
                    raise ValueError("search_replace requires string old/new")
                if old not in original:
                    raise ValueError(f"Could not find search text in {rel}")
                updated = original.replace(old, new, 1)
            elif action in {"replace", "create", "write"}:
                content = change.get("content")
                if not isinstance(content, str):
                    raise ValueError(f"{action} requires content for {rel}")
                updated = content
            else:
                raise ValueError(f"Unknown action {action}")
            changed_lines += abs(len((updated or "").splitlines()) - len((original or "").splitlines())) + 1
            if changed_lines > max_lines:
                raise ValueError(f"Change exceeds max lines ({max_lines})")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(updated, encoding="utf-8")
            applied.append(rel)
        return {"ok": True, "files": applied, "snapshots": snapshots}
    except Exception as exc:
        restore_snapshots(root, snapshots)
        return {"ok": False, "error": str(exc), "files": applied}


def restore_snapshots(root: Path, snapshots: dict[str, str | None]) -> None:
    for rel, content in snapshots.items():
        target = root / rel
        if content is None:
            if target.exists():
                target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
