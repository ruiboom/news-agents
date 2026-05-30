"""Unsplash search + image download.

Python handles the API calls; the Picture Editor agent picks among candidates
we pass in. Keeps the agent tool-free for MVP and makes rate-limiting trivial.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx

UNSPLASH_API = "https://api.unsplash.com/search/photos"
PLACEHOLDER = {
    "type": "placeholder",
    "url": None,
    "rights_status": "placeholder",
    "credit": "placeholder",
    "description": "neutral placeholder illustration",
    "download_url": None,
}


def _key() -> str | None:
    return os.environ.get("UNSPLASH_ACCESS_KEY") or None


async def search(query: str, per_page: int = 6) -> list[dict[str, Any]]:
    """Return a list of candidate photos for the query. Returns [] if no API key.

    Each candidate is a dict with url (display), download_url, credit, description,
    license info — safe to serialize and show to the Picture Editor agent.
    """
    key = _key()
    if not key:
        return []
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            UNSPLASH_API,
            params={"query": query, "per_page": per_page, "content_filter": "high"},
            headers={"Authorization": f"Client-ID {key}"},
        )
        resp.raise_for_status()
        data = resp.json()
    results = []
    for item in data.get("results", []):
        user = item.get("user") or {}
        results.append({
            "type": "photo",
            "url": item.get("urls", {}).get("regular"),
            "download_url": item.get("urls", {}).get("full"),
            "rights_status": "licensed",
            "credit": f"{user.get('name', 'Unknown')} / Unsplash",
            "description": item.get("alt_description") or item.get("description") or "",
            "unsplash_id": item.get("id"),
            "width": item.get("width"),
            "height": item.get("height"),
        })
    return results


async def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=60.0, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
    return dest
