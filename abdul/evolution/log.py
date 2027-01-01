"""Append-only log of every self-change attempt."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def write_log(log_dir: Path, payload: dict[str, Any]) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    path = log_dir / f"cycle_{stamp}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    index = log_dir / "history.jsonl"
    with index.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"log": path.name, **payload}) + "\n")
    return path


def read_history(log_dir: Path, limit: int = 20) -> list[dict[str, Any]]:
    index = Path(log_dir) / "history.jsonl"
    if not index.exists():
        return []
    items: list[dict[str, Any]] = []
    for line in index.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            items.append(payload)
    if limit > 0:
        items = items[-limit:]
    items.reverse()
    return items
