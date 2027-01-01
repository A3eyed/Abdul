"""Configuration loaded from environment, optional .env, and optional YAML."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from abdul.paths import data_dir, repo_root


def _as_bool(value: str | bool | None, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return value.strip().lower() in {"1", "true", "yes", "on"}


class PaidProviderConfig(BaseModel):
    enabled: bool = False
    api_key: str = ""
    base_url: str = ""
    model: str = ""


class EvolutionConfig(BaseModel):
    auto_merge: bool = True
    max_files: int = 5
    max_changed_lines: int = 400
    study_repos: list[str] = Field(default_factory=lambda: ["ollama/ollama", "ggml-org/llama.cpp"])
    require_tests: bool = True


class Settings(BaseModel):
    provider: str = "ollama"
    model: str = "qwen2.5:1.5b"
    ollama_base_url: str = "http://127.0.0.1:11434"
    llamacpp_base_url: str = "http://127.0.0.1:8081"
    host: str = "127.0.0.1"
    port: int = 8080
    data_dir: Path = Field(default_factory=data_dir)
    workspace: Path = Field(default_factory=repo_root)
    enable_shell: bool = True
    enable_web_search: bool = True
    searxng_url: str = ""
    github_token: str = ""
    github_owner: str = "A3eyed"
    github_repo: str = "Abdul"
    max_tool_rounds: int = 8
    request_timeout: float = 180.0
    evolution: EvolutionConfig = Field(default_factory=EvolutionConfig)
    paid_openai: PaidProviderConfig = Field(default_factory=PaidProviderConfig)
    paid_grok: PaidProviderConfig = Field(default_factory=PaidProviderConfig)
    paid_anthropic: PaidProviderConfig = Field(default_factory=PaidProviderConfig)

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "abdul.sqlite"

    @property
    def evolution_log_dir(self) -> Path:
        path = repo_root() / "evolution" / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path


def _github_token() -> str:
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN") or ""
    if token:
        return token
    try:
        import subprocess

        result = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=5)
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        return ""
    return ""


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        return {}
    return raw


def load_settings(env_file: str | Path | None = None) -> Settings:
    root = repo_root()
    load_dotenv(env_file or (root / ".env"), override=False)
    yaml_data = _load_yaml(root / "config.yaml")
    evo_yaml = yaml_data.get("evolution") or {}
    paid_yaml = yaml_data.get("paid") or {}

    evolution = EvolutionConfig(
        auto_merge=_as_bool(os.getenv("ABDUL_AUTO_MERGE"), evo_yaml.get("auto_merge", True)),
        max_files=int(os.getenv("ABDUL_EVOLVE_MAX_FILES", evo_yaml.get("max_files", 5))),
        max_changed_lines=int(os.getenv("ABDUL_EVOLVE_MAX_LINES", evo_yaml.get("max_changed_lines", 400))),
        study_repos=list(evo_yaml.get("study_repos") or ["ollama/ollama", "ggml-org/llama.cpp"]),
        require_tests=_as_bool(os.getenv("ABDUL_EVOLVE_REQUIRE_TESTS"), evo_yaml.get("require_tests", True)),
    )

    def paid(name: str, key_env: str, url_env: str, model_env: str, default_url: str, default_model: str) -> PaidProviderConfig:
        block = paid_yaml.get(name) or {}
        enabled = _as_bool(os.getenv(f"ABDUL_ENABLE_{name.upper()}"), bool(block.get("enabled", False)))
        return PaidProviderConfig(
            enabled=enabled,
            api_key=os.getenv(key_env, block.get("api_key", "")) or "",
            base_url=os.getenv(url_env, block.get("base_url", default_url)) or default_url,
            model=os.getenv(model_env, block.get("model", default_model)) or default_model,
        )

    data = os.getenv("ABDUL_DATA_DIR")
    workspace = os.getenv("ABDUL_WORKSPACE")
    return Settings(
        provider=os.getenv("ABDUL_PROVIDER", yaml_data.get("provider", "ollama")).strip().lower(),
        model=os.getenv("ABDUL_MODEL", yaml_data.get("model", "qwen2.5:1.5b")),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", yaml_data.get("ollama_base_url", "http://127.0.0.1:11434")),
        llamacpp_base_url=os.getenv("LLAMACPP_BASE_URL", yaml_data.get("llamacpp_base_url", "http://127.0.0.1:8081")),
        host=os.getenv("ABDUL_HOST", yaml_data.get("host", "127.0.0.1")),
        port=int(os.getenv("ABDUL_PORT", yaml_data.get("port", 8080))),
        data_dir=Path(data).expanduser() if data else data_dir(),
        workspace=Path(workspace).expanduser().resolve() if workspace else repo_root(),
        enable_shell=_as_bool(os.getenv("ABDUL_ENABLE_SHELL"), yaml_data.get("enable_shell", True)),
        enable_web_search=_as_bool(os.getenv("ABDUL_ENABLE_WEB_SEARCH"), yaml_data.get("enable_web_search", True)),
        searxng_url=os.getenv("SEARXNG_URL", yaml_data.get("searxng_url", "")) or "",
        github_token=_github_token(),
        github_owner=os.getenv("GITHUB_OWNER", yaml_data.get("github_owner", "A3eyed")),
        github_repo=os.getenv("GITHUB_REPO", yaml_data.get("github_repo", "Abdul")),
        max_tool_rounds=int(os.getenv("ABDUL_MAX_TOOL_ROUNDS", yaml_data.get("max_tool_rounds", 8))),
        request_timeout=float(os.getenv("ABDUL_TIMEOUT", yaml_data.get("request_timeout", 180))),
        evolution=evolution,
        paid_openai=paid("openai", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "https://api.openai.com/v1", "gpt-4o-mini"),
        paid_grok=paid("grok", "XAI_API_KEY", "XAI_BASE_URL", "XAI_MODEL", "https://api.x.ai/v1", "grok-3"),
        paid_anthropic=paid("anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "https://api.anthropic.com", "claude-3-5-haiku-latest"),
    )
