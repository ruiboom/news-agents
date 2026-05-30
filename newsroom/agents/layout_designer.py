"""Layout Designer: decides homepage placement, template, components."""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole


async def design(story: dict[str, Any], edition_slots_used: dict[str, int] | None = None) -> ParsedHandoff:
    slots_used = edition_slots_used or {}
    user = (
        f"Story ID: {story['story_id']}\n"
        f"Section: {story.get('section')}\n"
        f"Format: {story.get('format')}\n"
        f"Priority: {story.get('priority')}\n\n"
        "Story package (subedit + visuals):\n```json\n"
        f"{json.dumps({'subedit': story.get('subedit'), 'visuals': story.get('visuals')}, indent=2, default=str)}\n```\n\n"
        "Slots already used in this edition:\n```json\n"
        f"{json.dumps(slots_used)}\n```\n\n"
        "Constraints:\n"
        "- Only ONE hero_primary per edition.\n"
        "- Up to TWO hero_secondary per edition.\n"
        "- News briefs should get brief_card + standard_card slot.\n"
        "- Explainers should get longform template.\n"
        "- If the headline exceeds the slot's char limit, flag it in responsive_notes and suggest "
        "which alternate headline from subedit.headline_options fits better.\n\n"
        "Return the handoff wrapper with agent='layout_designer' and a Layout object."
    )
    return await run_agent(
        AgentRole.LAYOUT_DESIGNER,
        user,
        system_prompt=load_prompt("layout_designer"),
    )
