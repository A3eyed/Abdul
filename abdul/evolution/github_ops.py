"""Local git + GitHub PR helpers for the evolution loop."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Any


def run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, check=check)


def git_available(root: Path) -> bool:
    result = run(["git", "rev-parse", "--is-inside-work-tree"], root, check=False)
    return result.returncode == 0 and result.stdout.strip() == "true"


def current_sha(root: Path) -> str:
    return run(["git", "rev-parse", "HEAD"], root).stdout.strip()


def is_dirty(root: Path) -> bool:
    return bool(run(["git", "status", "--porcelain"], root).stdout.strip())


def create_branch(root: Path, name: str) -> None:
    run(["git", "checkout", "-b", name], root)


def checkout(root: Path, name: str) -> None:
    run(["git", "checkout", name], root)


def commit_all(root: Path, message: str, paths: list[str]) -> None:
    run(["git", "add", "--", *paths], root)
    run(["git", "commit", "-m", message], root)


def push_branch(root: Path, name: str) -> dict[str, Any]:
    result = run(["git", "push", "-u", "origin", name], root, check=False)
    return {"ok": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}


def create_pr(root: Path, title: str, body: str, head: str, base: str = "main") -> dict[str, Any]:
    env = os.environ.copy()
    result = subprocess.run(
        ["gh", "pr", "create", "--title", title, "--body", body, "--head", head, "--base", base],
        cwd=root,
        text=True,
        capture_output=True,
        env=env,
    )
    return {"ok": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}


def merge_pr(root: Path, pr: str) -> dict[str, Any]:
    result = subprocess.run(
        ["gh", "pr", "merge", pr, "--squash", "--delete-branch"],
        cwd=root,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        result = subprocess.run(
            ["gh", "pr", "merge", pr, "--merge", "--delete-branch"],
            cwd=root,
            text=True,
            capture_output=True,
        )
    return {"ok": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}


def revert_last(root: Path) -> dict[str, Any]:
    result = run(["git", "revert", "--no-edit", "HEAD"], root, check=False)
    return {"ok": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}
