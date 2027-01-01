"""GitHub operations using the public API. A token is optional for public reads."""

from __future__ import annotations

from typing import Any

import httpx


class GitHubTools:
    def __init__(self, token: str = "", default_owner: str = "A3eyed", default_repo: str = "Abdul"):
        self.token = token
        self.default_owner = default_owner
        self.default_repo = default_repo

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "AbdulAssistant/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        r = httpx.get(f"https://api.github.com{path}", headers=self._headers(), params=params, timeout=30.0)
        if r.status_code >= 400:
            return {"error": f"GitHub {r.status_code}", "body": r.text[:500]}
        return r.json()

    def search_repos(self, query: str, limit: int = 5) -> dict:
        data = self._get("/search/repositories", {"q": query, "per_page": limit})
        if isinstance(data, dict) and data.get("error"):
            return data
        items = []
        for repo in data.get("items", [])[:limit]:
            items.append(
                {
                    "full_name": repo.get("full_name"),
                    "description": repo.get("description"),
                    "stars": repo.get("stargazers_count"),
                    "url": repo.get("html_url"),
                }
            )
        return {"query": query, "results": items}

    def read_file(self, repo: str, path: str, ref: str | None = None) -> dict:
        owner_repo = repo if "/" in repo else f"{self.default_owner}/{repo}"
        params = {"ref": ref} if ref else None
        data = self._get(f"/repos/{owner_repo}/contents/{path.lstrip('/')}", params)
        if isinstance(data, dict) and data.get("error"):
            return data
        if isinstance(data, list):
            return {"type": "dir", "entries": [i.get("path") for i in data[:100]]}
        import base64

        content = data.get("content") or ""
        encoding = data.get("encoding")
        text = base64.b64decode(content).decode("utf-8", errors="replace") if encoding == "base64" else content
        return {"repo": owner_repo, "path": path, "content": text[:20000], "truncated": len(text) > 20000}

    def list_issues(self, repo: str | None = None, state: str = "open", limit: int = 10) -> dict:
        owner_repo = repo or f"{self.default_owner}/{self.default_repo}"
        if "/" not in owner_repo:
            owner_repo = f"{self.default_owner}/{owner_repo}"
        data = self._get(f"/repos/{owner_repo}/issues", {"state": state, "per_page": limit})
        if isinstance(data, dict) and data.get("error"):
            return data
        issues = []
        for item in data[:limit]:
            issues.append(
                {
                    "number": item.get("number"),
                    "title": item.get("title"),
                    "state": item.get("state"),
                    "url": item.get("html_url"),
                    "pull_request": bool(item.get("pull_request")),
                }
            )
        return {"repo": owner_repo, "issues": issues}

    def get_repo(self, repo: str) -> dict:
        owner_repo = repo if "/" in repo else f"{self.default_owner}/{repo}"
        data = self._get(f"/repos/{owner_repo}")
        if isinstance(data, dict) and data.get("error"):
            return data
        return {
            "full_name": data.get("full_name"),
            "description": data.get("description"),
            "default_branch": data.get("default_branch"),
            "stars": data.get("stargazers_count"),
            "url": data.get("html_url"),
        }
