"""Publisher: produces the final publish directive; Python does the actual writes.

The agent validates that approval + QA pass exist and emits structured metadata.
newsroom.orchestrator then calls newsroom.tools.cms to persist the article.
"""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole


async def directive(story: dict[str, Any], editor_decision: dict[str, Any]) -> ParsedHandoff:
    user = (
        f"Story ID: {story['story_id']}\n"
        f"Current status: {story.get('status')}\n\n"
        "Full story package:\n```json\n"
        f"{json.dumps(story, indent=2, default=str)}\n```\n\n"
        "Editor approval decision:\n```json\n"
        f"{json.dumps(editor_decision, indent=2, default=str)}\n```\n\n"
        "Checks:\n"
        "- Confirm editor_decision.decision == 'approve' and qa.verdict in (PASS, PASS_WITH_MINOR_FIXES).\n"
        "- Confirm story has section, slug, subedit.edited_body, and hero_image metadata (or explicitly no image).\n"
        "- If ANY check fails, return status='blocked' with risks populated.\n\n"
        "Emit a publish directive with:\n"
        "```json\n"
        "{\n"
        "  \"chosen_headline\": \"...\",       // final headline from editor_decision or subedit\n"
        "  \"chosen_standfirst\": \"...\",     // from draft or subedit\n"
        "  \"published_at\": \"ISO8601\",\n"
        "  \"homepage_slot\": \"hero_primary|hero_secondary|lead_section|standard_card|ticker|none\",\n"
        "  \"seo_title\": \"...\",             // optional, under 60 chars\n"
        "  \"meta_description\": \"...\",      // optional, under 160 chars\n"
        "  \"tags\": [\"...\"]\n"
        "}\n"
        "```\n"
        "Return the handoff wrapper with agent='publisher'. Python will then write the Markdown file."
    )
    return await run_agent(
        AgentRole.PUBLISHER,
        user,
        system_prompt=load_prompt("publisher"),
    )
