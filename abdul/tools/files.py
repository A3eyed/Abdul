"""Sandboxed file operations."""

from __future__ import annotations

from pathlib import Path


class FileTools:
    def __init__(self, roots: list[Path]):
        self.roots = [p.resolve() for p in roots]

    def _resolve(self, path: str) -> Path:
        raw = Path(path).expanduser()
        resolved = raw.resolve() if raw.is_absolute() else (self.roots[0] / raw).resolve()
        if not any(resolved == root or root in resolved.parents for root in self.roots):
            raise PermissionError(f"Path is outside allowed roots: {path}")
        return resolved

    def read_file(self, path: str, max_chars: int = 20000) -> dict:
        target = self._resolve(path)
        if not target.exists() or not target.is_file():
            return {"error": f"File not found: {path}"}
        text = target.read_text(encoding="utf-8", errors="replace")
        truncated = len(text) > max_chars
        return {"path": str(target), "content": text[:max_chars], "truncated": truncated}

    def write_file(self, path: str, content: str) -> dict:
        target = self._resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {"ok": True, "path": str(target), "bytes": len(content.encode("utf-8"))}

    def list_dir(self, path: str = ".") -> dict:
        target = self._resolve(path)
        if not target.exists() or not target.is_dir():
            return {"error": f"Directory not found: {path}"}
        entries = []
        for child in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            entries.append({"name": child.name, "type": "dir" if child.is_dir() else "file"})
        return {"path": str(target), "entries": entries[:200]}
