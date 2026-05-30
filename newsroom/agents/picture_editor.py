"""Picture Editor: given pre-fetched Unsplash candidates, picks the best one."""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole


async def select(story: dict[str, Any], candidates: list[dict[str, Any]]) -> ParsedHandoff:
    if candidates:
        candidates_blob = json.dumps(candidates, indent=2, default=str)
        instruction = (
            "Pick the best candidate below, OR return a placeholder if none are suitable. "
            "Write an accurate caption (describes the scene) and alt text (accessibility — "
            "what's visually present). Do NOT pick a misleading image."
        )
    else:
        candidates_blob = "[]  # no Unsplash candidates available (no API key or no matches)"
        instruction = (
            "No image candidates are available. Return a placeholder asset with honest "
            "caption/alt text stating it is a placeholder."
        )

    user = (
        f"Story ID: {story['story_id']}\n"
        f"Section: {story.get('section')}\n\n"
        "Story subedit (use the edited body + teaser to judge what image fits):\n```json\n"
        f"{json.dumps(story.get('subedit'), indent=2, default=str)}\n```\n\n"
        "Candidates:\n```json\n"
        f"{candidates_blob}\n```\n\n"
        f"{instruction}\n\n"
        "Return the handoff wrapper with agent='picture_editor' and output as a Visuals object. "
        "The `selected_asset.url` must come from a candidate (do not invent URLs). "
        "If you choose placeholder, set `selected_asset.type`='placeholder' and url=null."
    )
    return await run_agent(
        AgentRole.PICTURE_EDITOR,
        user,
        system_prompt=load_prompt("picture_editor"),
    )
