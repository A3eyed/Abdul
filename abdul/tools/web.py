"""Free web search via SearXNG (optional) or DuckDuckGo."""

from __future__ import annotations

from typing import Any

import httpx


def _searxng(query: str, base_url: str, limit: int) -> list[dict[str, Any]]:
    r = httpx.get(
        f"{base_url.rstrip('/')}/search",
        params={"q": query, "format": "json"},
        timeout=20.0,
        headers={"User-Agent": "AbdulAssistant/1.0"},
    )
    r.raise_for_status()
    results = []
    for item in r.json().get("results", [])[:limit]:
        results.append(
            {
                "title": item.get("title"),
                "url": item.get("url"),
                "snippet": item.get("content") or item.get("snippet"),
            }
        )
    return results


def _ddgs(query: str, limit: int) -> list[dict[str, Any]]:
    try:
        from ddgs import DDGS
    except ImportError:  # older package name
        from duckduckgo_search import DDGS  # type: ignore

    results = []
    with DDGS() as client:
        for item in client.text(query, max_results=limit):
            results.append(
                {
                    "title": item.get("title"),
                    "url": item.get("href") or item.get("url"),
                    "snippet": item.get("body") or item.get("description"),
                }
            )
    return results


def _ddg_html(query: str, limit: int) -> list[dict[str, Any]]:
    r = httpx.get(
        "https://html.duckduckgo.com/html/",
        params={"q": query},
        timeout=20.0,
        headers={"User-Agent": "AbdulAssistant/1.0"},
        follow_redirects=True,
    )
    r.raise_for_status()
    results: list[dict[str, Any]] = []
    # Minimal parse without extra deps.
    chunks = r.text.split('class="result__a"')
    for chunk in chunks[1 : limit + 1]:
        href = ""
        title = ""
        if 'href="' in chunk:
            href = chunk.split('href="', 1)[1].split('"', 1)[0]
        if ">" in chunk:
            title = chunk.split(">", 1)[1].split("<", 1)[0]
        snippet = ""
        if 'class="result__snippet"' in chunk:
            snippet = chunk.split('class="result__snippet"', 1)[1]
            snippet = snippet.split(">", 1)[-1].split("<", 1)[0]
        results.append({"title": title, "url": href, "snippet": snippet})
    return results


def web_search(query: str, limit: int = 5, searxng_url: str = "") -> dict:
    query = (query or "").strip()
    if not query:
        return {"error": "query is required"}
    errors: list[str] = []
    if searxng_url:
        try:
            return {"query": query, "engine": "searxng", "results": _searxng(query, searxng_url, limit)}
        except Exception as exc:
            errors.append(f"searxng: {exc}")
    try:
        return {"query": query, "engine": "duckduckgo", "results": _ddgs(query, limit)}
    except Exception as exc:
        errors.append(f"ddgs: {exc}")
    try:
        return {"query": query, "engine": "duckduckgo-html", "results": _ddg_html(query, limit), "warnings": errors}
    except Exception as exc:
        errors.append(f"html: {exc}")
        return {"error": "web search failed", "details": errors}


def fetch_url(url: str, max_chars: int = 12000) -> dict:
    if not url.startswith(("http://", "https://")):
        return {"error": "url must start with http:// or https://"}
    try:
        r = httpx.get(url, timeout=20.0, follow_redirects=True, headers={"User-Agent": "AbdulAssistant/1.0"})
        text = r.text[:max_chars]
        return {"url": str(r.url), "status_code": r.status_code, "content": text, "truncated": len(r.text) > max_chars}
    except Exception as exc:
        return {"error": str(exc)}
