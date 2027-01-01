"""Self-improvement loop: study, propose, test, apply, log, roll back."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from abdul.config import Settings, load_settings
from abdul.evolution.github_ops import (
    commit_all,
    create_branch,
    create_pr,
    current_sha,
    git_available,
    is_dirty,
    merge_pr,
    push_branch,
    revert_last,
)
from abdul.evolution.log import write_log
from abdul.evolution.patch import apply_changes, restore_snapshots
from abdul.llm.base import ChatMessage, LLMClient
from abdul.llm.factory import build_llm
from abdul.paths import repo_root
from abdul.tools.github import GitHubTools

PROPOSAL_INSTRUCTIONS = """
You improve the Abdul codebase. Study the notes and propose a SMALL, safe change.
Reply with ONLY JSON:
{
  "summary": "one sentence",
  "rationale": "why this helps",
  "studied": ["what you looked at"],
  "changes": [
    {"path": "README.md", "action": "search_replace", "old": "exact text", "new": "replacement"}
  ]
}
Rules:
- Touch at most 3 files.
- Prefer docs, tests, or small reliability fixes.
- Do not edit secrets, .env, or data files.
- If nothing useful is safe, return {"summary":"no-op","rationale":"...","studied":[],"changes":[]}.
""".strip()


def _read_if_exists(path: Path, limit: int = 4000) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[:limit]


def gather_context(root: Path, settings: Settings) -> dict[str, Any]:
    github = GitHubTools(settings.github_token, settings.github_owner, settings.github_repo)
    studied = []
    repos = [] if os.getenv("ABDUL_EVOLVE_SKIP_STUDY") else settings.evolution.study_repos[:2]
    for repo in repos:
        info = github.get_repo(repo)
        readme = github.read_file(repo, "README.md")
        studied.append(
            {
                "repo": repo,
                "info": {k: info.get(k) for k in ("full_name", "description", "stars") if isinstance(info, dict)},
                "readme_excerpt": (readme.get("content") or readme.get("error") or "")[:1500],
            }
        )
    files = []
    for rel in ["README.md", "abdul/agent.py", "abdul/config.py", "personality/SYSTEM.md"]:
        files.append({"path": rel, "excerpt": _read_if_exists(root / rel, 1200)})
    if os.getenv("ABDUL_EVOLVE_SKIP_BASELINE") or os.getenv("PYTEST_CURRENT_TEST"):
        baseline = {"returncode": 0, "stdout": "skipped", "stderr": ""}
    else:
        tests = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--tb=no"],
            cwd=root,
            text=True,
            capture_output=True,
        )
        baseline = {
            "returncode": tests.returncode,
            "stdout": tests.stdout[-1500:],
            "stderr": tests.stderr[-800:],
        }
    return {
        "readme": _read_if_exists(root / "README.md", 2000),
        "files": files,
        "open_source": studied,
        "baseline_tests": baseline,
    }


def parse_proposal(text: str) -> dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = raw.strip("`")
        raw = raw.replace("json", "", 1).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("Model did not return a JSON proposal")
    data = json.loads(raw[start : end + 1])
    if not isinstance(data, dict):
        raise ValueError("Proposal JSON must be an object")
    data.setdefault("changes", [])
    data.setdefault("summary", "untitled")
    data.setdefault("studied", [])
    return data


def run_tests(root: Path) -> dict[str, Any]:
    # Nested pytest would recurse when the evolution tests themselves invoke the loop.
    if os.getenv("PYTEST_CURRENT_TEST") and not os.getenv("ABDUL_EVOLVE_NESTED_TESTS"):
        result = subprocess.run(
            [sys.executable, "-c", "from abdul.agent import Agent; print('nested-skip')"],
            cwd=root,
            text=True,
            capture_output=True,
            env={**os.environ, "ABDUL_PROVIDER": "mock"},
        )
        return {
            "ok": result.returncode == 0,
            "returncode": result.returncode,
            "stdout": result.stdout[-4000:],
            "stderr": result.stderr[-2000:],
            "skipped_full_suite": True,
        }
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=root,
        text=True,
        capture_output=True,
    )
    return {
        "ok": result.returncode == 0,
        "returncode": result.returncode,
        "stdout": result.stdout[-4000:],
        "stderr": result.stderr[-2000:],
    }


def smoke_startup(root: Path) -> dict[str, Any]:
    result = subprocess.run(
        [sys.executable, "-c", "from abdul.cli import main; from abdul.agent import Agent; print('ok')"],
        cwd=root,
        text=True,
        capture_output=True,
        env={**os.environ, "ABDUL_PROVIDER": "mock"},
    )
    return {"ok": result.returncode == 0, "stdout": result.stdout, "stderr": result.stderr}


def run_evolution(
    *,
    dry_run: bool = True,
    settings: Settings | None = None,
    llm: LLMClient | None = None,
    apply_local: bool = False,
) -> dict[str, Any]:
    settings = settings or load_settings()
    root = repo_root()
    started = datetime.now(timezone.utc).isoformat()
    log: dict[str, Any] = {
        "timestamp": started,
        "dry_run": dry_run,
        "auto_merge": settings.evolution.auto_merge,
        "status": "started",
    }
    try:
        client = build_llm(settings, override=llm)
        context = gather_context(root, settings)
        log["studied"] = [item.get("repo") for item in context.get("open_source", [])]
        prompt = (
            PROPOSAL_INSTRUCTIONS
            + "\n\nCurrent project notes:\n"
            + json.dumps(
                {
                    "readme": context["readme"][:1500],
                    "files": context["files"],
                    "open_source": context["open_source"],
                    "baseline_tests_ok": context["baseline_tests"]["returncode"] == 0,
                },
                indent=2,
            )[:12000]
        )
        response = client.chat(
            [ChatMessage("system", "You are Abdul's self-improvement planner."), ChatMessage("user", prompt)],
            temperature=0.1,
        )
        proposal = parse_proposal(response.content)
        log["proposal"] = proposal
        changes = proposal.get("changes") or []
        if not changes:
            log["status"] = "no_changes"
            log["log_path"] = str(write_log(settings.evolution_log_dir, log))
            return log

        applied = apply_changes(root, changes, settings.evolution.max_files, settings.evolution.max_changed_lines)
        snapshots = applied.get("snapshots") or {}
        log["apply"] = {"ok": applied.get("ok"), "files": applied.get("files"), "error": applied.get("error")}
        if not applied.get("ok"):
            restore_snapshots(root, snapshots)
            log["status"] = "apply_failed"
            log["log_path"] = str(write_log(settings.evolution_log_dir, log))
            return log

        try:
            tests = run_tests(root) if settings.evolution.require_tests else {"ok": True, "skipped": True}
            smoke = smoke_startup(root)
            log["tests"] = {"ok": tests.get("ok"), "returncode": tests.get("returncode"), "stdout": tests.get("stdout")}
            log["smoke"] = smoke

            if not tests.get("ok") or not smoke.get("ok"):
                restore_snapshots(root, snapshots)
                log["status"] = "rolled_back"
                log["reason"] = "tests or startup failed"
                log["log_path"] = str(write_log(settings.evolution_log_dir, log))
                return log

            if dry_run and not apply_local:
                restore_snapshots(root, snapshots)
                log["status"] = "dry_run_ok"
                log["note"] = "Change tested successfully and reverted because this was a dry-run."
                log["log_path"] = str(write_log(settings.evolution_log_dir, log))
                return log
        except Exception:
            restore_snapshots(root, snapshots)
            raise

        if not git_available(root):
            log["status"] = "applied_local"
            log["log_path"] = str(write_log(settings.evolution_log_dir, log))
            return log

        if is_dirty(root) and dry_run:
            restore_snapshots(root, applied.get("snapshots") or {})

        branch = f"abdul-evolve-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        base_sha = current_sha(root)
        create_branch(root, branch)
        files = list(applied.get("files") or [])
        log_path = write_log(settings.evolution_log_dir, {**log, "status": "committing"})
        files.append(str(log_path.relative_to(root)))
        commit_all(root, f"Abdul self-improvement: {proposal.get('summary')}", files)
        push = push_branch(root, branch)
        log["push"] = push
        pr = create_pr(
            root,
            title=f"Abdul self-improvement: {proposal.get('summary')}",
            body=f"{proposal.get('rationale')}\n\nAuto-merge: {settings.evolution.auto_merge}",
            head=branch,
        )
        log["pr"] = pr
        if settings.evolution.auto_merge and tests.get("ok") and pr.get("ok"):
            merged = merge_pr(root, pr.get("stdout", "").strip() or branch)
            log["merge"] = merged
            post = run_tests(root)
            post_smoke = smoke_startup(root)
            log["post_merge_tests"] = {"ok": post.get("ok")}
            if not post.get("ok") or not post_smoke.get("ok"):
                log["rollback"] = revert_last(root)
                log["status"] = "merged_then_rolled_back"
            else:
                log["status"] = "merged"
        else:
            log["status"] = "pr_opened" if pr.get("ok") else "committed_local"
        log["base_sha"] = base_sha
        log["log_path"] = str(write_log(settings.evolution_log_dir, log))
        return log
    except Exception as exc:
        log["status"] = "error"
        log["error"] = str(exc)
        log["log_path"] = str(write_log(settings.evolution_log_dir, log))
        return log
