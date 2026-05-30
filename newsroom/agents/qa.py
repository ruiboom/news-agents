"""QA: validates factual consistency, links, metadata, and rendering safety."""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole
from newsroom.tools.web import check_links


def _collect_urls(story: dict[str, Any]) -> list[str]:
    """Walk the story package for any source URLs to verify."""
    urls: list[str] = []
    seen: set[str] = set()

    def add(url: Any) -> None:
        if isinstance(url, str) and url.startswith(("http://", "https://")) and url not in seen:
            seen.add(url)
            urls.append(url)

    for key in ("research_packet", "draft", "subedit"):
        section = story.get(key) or {}
        for src in section.get("sources", []) or []:
            if isinstance(src, dict):
                add(src.get("url"))
            elif isinstance(src, str):
                add(src)
    return urls


async def review(story: dict[str, Any]) -> ParsedHandoff:
    urls = _collect_urls(story)
    link_results = await check_links(urls)
    user = (
        f"Story ID: {story['story_id']}\n"
        f"Section: {story.get('section')}\n"
        f"Format: {story.get('format')}\n\n"
        "Full story package (research_packet, draft, subedit, visuals, layout):\n```json\n"
        f"{json.dumps(story, indent=2, default=str)}\n```\n\n"
        "Link reachability has been pre-checked for you (you cannot fetch URLs "
        "yourself). Treat any non-2xx on a load-bearing source as grounds for "
        "BLOCK; treat 2xx links as verified.\n\n"
        f"Link checks (JSON):\n```json\n{json.dumps(link_results, indent=2)}\n```\n\n"
        "Run the QA checks listed in your system prompt. Compare headline "
        "certainty against body certainty. Verify all required metadata.\n\n"
        "Return the handoff wrapper with agent='qa' and output as a QA object."
    )
    return await run_agent(AgentRole.QA, user, system_prompt=load_prompt("qa"))
