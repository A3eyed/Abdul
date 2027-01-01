"""Run Python snippets and optional shell commands with timeouts."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

BLOCKED_SHELL = (
    "rm -rf /",
    "mkfs",
    ":(){",
    "dd if=",
    "shutdown",
    "reboot",
    "> /dev/sd",
)


def run_python(code: str, timeout: int = 20, cwd: str | None = None) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as handle:
        handle.write(code)
        script = handle.name
    try:
        result = subprocess.run(
            [sys.executable, script],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout[-8000:],
            "stderr": result.stderr[-4000:],
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Python timed out after {timeout}s"}
    finally:
        Path(script).unlink(missing_ok=True)


def run_shell(command: str, timeout: int = 30, cwd: str | None = None, enabled: bool = True) -> dict:
    if not enabled:
        return {"error": "Shell execution is disabled"}
    lowered = command.lower()
    if any(token in lowered for token in BLOCKED_SHELL):
        return {"error": "Command blocked by safety policy"}
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout[-8000:],
            "stderr": result.stderr[-4000:],
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Command timed out after {timeout}s"}
