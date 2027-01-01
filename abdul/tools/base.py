"""Tool primitives."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any]

    def summary(self) -> str:
        props = self.parameters.get("properties") or {}
        args = ", ".join(props.keys())
        return f"{self.name}({args}): {self.description}"
