"""Web search + link reachability for the local-Ollama pipeline.

Python runs both the discovery search and the URL probing; the agents are
single-turn and just consume the resulting JSON. This avoids a multi-turn
tool-call loop and keeps `_collect()` simple.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

from newsroom.broadcast import broadcast

_USER_AGENT = "NewsroomBot/1.0 (+local-newsroom)"


async def search(query: str, n: int = 5) -> list[dict[str, Any]]:
    """DuckDuckGo text search via the `ddgs` package.

    Returns up to `n` candidates as `{title, url, snippet, published_at?}`.
    Returns [] on rate-limit or network error (broadcasts a `tool_error` event).
    The package is sync; we run it in a worker thread.
    """
    def _run() -> list[dict[str, Any]]:
        from ddgs import DDGS  # local import — heavy deps (lxml, primp)
        with DDGS() as ddgs:
            return list(ddgs.text(query, max_results=n))

    try:
        raw = await asyncio.to_thread(_run)
    except Exception as e:
        broadcast("tool_error", tool="web.search", query=query, error=str(e))
        return []

    out: list[dict[str, Any]] = []
    for r in raw:
        url = r.get("href") or r.get("url") or ""
        if not url:
            continue
        item: dict[str, Any] = {
            "title": r.get("title", "").strip(),
            "url": url,
            "snippet": (r.get("body") or r.get("snippet") or "").strip(),
        }
        if r.get("published") or r.get("date"):
            item["published_at"] = r.get("published") or r.get("date")
        out.append(item)
    return out


async def fetch_article(url: str) -> dict[str, Any] | None:
    """Fetch a URL and extract title + description so it can be fed to the
    pipeline as a single synthetic research candidate.

    Returns `{title, url, snippet, published_at?}` (same shape as `search()`
    items) or `None` on any failure. lxml is already an indirect dependency
    via `ddgs`, so HTML parsing has no extra cost.
    """
    timeout = httpx.Timeout(15.0, connect=5.0)
    headers = {"User-Agent": _USER_AGENT}
    try:
        async with httpx.AsyncClient(headers=headers, timeout=timeout, follow_redirects=True) as client:
            r = await client.get(url)
            r.raise_for_status()
            content = r.text
    except Exception as e:
        broadcast("tool_error", tool="web.fetch_article", url=url, error=str(e))
        return None

    try:
        from lxml import html as lxml_html
        tree = lxml_html.fromstring(content)
    except Exception as e:
        broadcast("tool_error", tool="web.fetch_article", url=url, error=f"parse: {e}")
        return None

    def first(xpaths: list[str]) -> str:
        for xp in xpaths:
            vals = tree.xpath(xp)
            if vals:
                v = vals[0]
                v = v.text if hasattr(v, "text") else v
                if v and str(v).strip():
                    return str(v).strip()
        return ""

    title = first([
        '//meta[@property="og:title"]/@content',
        '//meta[@name="twitter:title"]/@content',
        '//h1[1]/text()',
        '//title/text()',
    ])
    snippet = first([
        '//meta[@property="og:description"]/@content',
        '//meta[@name="description"]/@content',
        '//meta[@name="twitter:description"]/@content',
    ])
    if not snippet:
        # Fallback: first <p> with substantive text
        for p in tree.xpath('//article//p|//main//p|//p')[:5]:
            text = (p.text_content() or "").strip()
            if len(text) > 80:
                snippet = text[:400]
                break
    published_at = first([
        '//meta[@property="article:published_time"]/@content',
        '//meta[@name="pubdate"]/@content',
        '//time/@datetime',
    ])

    if not title:
        return None
    item: dict[str, Any] = {"title": title, "url": str(r.url), "snippet": snippet}
    if published_at:
        item["published_at"] = published_at
    return item


async def check_links(urls: list[str]) -> list[dict[str, Any]]:
    """Probe each URL with a single GET; return reachability rows.

    Each row is `{url, status, ok, error?}`. `ok` is True for HTTP 2xx/3xx.
    Concurrent up to 5 at a time. Any single-URL failure is captured per-row
    rather than raised, so the whole batch never aborts.
    """
    if not urls:
        return []
    sem = asyncio.Semaphore(5)
    timeout = httpx.Timeout(10.0, connect=5.0)
    headers = {"User-Agent": _USER_AGENT}

    async def _one(client: httpx.AsyncClient, url: str) -> dict[str, Any]:
        async with sem:
            try:
                r = await client.get(url)
                return {"url": url, "status": r.status_code, "ok": r.is_success or r.is_redirect}
            except httpx.HTTPError as e:
                return {"url": url, "status": None, "ok": False, "error": type(e).__name__}
            except Exception as e:  # noqa: BLE001 — never abort the batch
                return {"url": url, "status": None, "ok": False, "error": str(e)}

    async with httpx.AsyncClient(
        headers=headers, timeout=timeout, follow_redirects=True
    ) as client:
        return await asyncio.gather(*[_one(client, u) for u in urls])
