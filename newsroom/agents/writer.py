"""Writer agent: produces a first draft from the approved research packet."""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_house_style, load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole


def _system() -> str:
    return load_prompt("writer") + "\n\n## House style\n\n" + load_house_style()


async def draft(story: dict[str, Any]) -> ParsedHandoff:
    packet = story.get("research_packet")
    brief = story.get("editor_assignment")
    user = (
        f"Story ID: {story['story_id']}\n"
        f"Section: {story.get('section')}\n"
        f"Format: {story.get('format')}\n\n"
        "Assignment brief:\n```json\n"
        f"{json.dumps(brief, indent=2, default=str)}\n```\n\n"
        "Approved research packet:\n```json\n"
        f"{json.dumps(packet, indent=2, default=str)}\n```\n\n"
        "Write the draft. You may only use facts present in this packet. "
        "Flag anything unclear in fact_queries rather than inventing.\n\n"
        "Return the handoff wrapper with agent='writer'."
    )
    return await run_agent(AgentRole.WRITER, user, system_prompt=_system())
