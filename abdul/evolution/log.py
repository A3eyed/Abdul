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
