"""Repository and data paths."""

from __future__ import annotations

import os
from pathlib import Path


def repo_root() -> Path:
    env = os.getenv("ABDUL_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    here = Path(__file__).resolve()
    for candidate in [here.parent.parent, Path.cwd()]:
        if (candidate / "pyproject.toml").exists() or (candidate / "personality" / "SYSTEM.md").exists():
            return candidate
    return Path.cwd()


def data_dir() -> Path:
    env = os.getenv("ABDUL_DATA_DIR")
    path = Path(env).expanduser() if env else repo_root() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def personality_path() -> Path:
    return repo_root() / "personality" / "SYSTEM.md"
