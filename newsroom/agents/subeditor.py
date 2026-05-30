"""Subeditor: tightens copy, writes headline/subhead/teaser options."""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_house_style, load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole


def _system() -> str:
    return load_prompt("subeditor") + "\n\n## House style\n\n" + load_house_style()


async def edit(story: dict[str, Any], required_fixes: list[str] | None = None) -> ParsedHandoff:
    draft = story.get("draft")
    extra = ""
    if required_fixes:
        extra = (
            "\n\nQA required these fixes in the previous round — apply them:\n- "
            + "\n- ".join(required_fixes)
        )
    user = (
        f"Story ID: {story['story_id']}\n"
        f"Format: {story.get('format')}\n\n"
        "Draft to subedit:\n```json\n"
        f"{json.dumps(draft, indent=2, default=str)}\n```"
        f"{extra}\n\n"
        "Produce the Subedit object with 3 headline options, 2 subhead options, a homepage "
        "teaser, the edited body, and any style flags. Do not add facts.\n\n"
        "Return the handoff wrapper with agent='subeditor'."
    )
    return await run_agent(AgentRole.SUBEDITOR, user, system_prompt=_system())
