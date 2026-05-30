"""Research agent: scans a beat and returns ranked pitches."""
from __future__ import annotations

import json

from newsroom.agents.base import load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole
from newsroom.tools.web import search


async def pitch(beat: str, time_window: str = "24h", beat_description: str = "") -> ParsedHandoff:
    system = (
        load_prompt("research")
        .replace("{{TOPIC}}", beat)
        .replace("{{TIME_WINDOW}}", time_window)
    )
    query = f"{beat_description or beat} news latest {time_window}".strip()
    candidates = await search(query, n=8)
    user = (
        f"Beat: {beat}\n"
        f"Beat description: {beat_description}\n"
        f"Time window: latest {time_window}\n\n"
        "A web search has already been run for you — pick the 3-5 strongest "
        "candidate stories from the list below and produce Research Packets. "
        "You cannot fetch additional URLs; work from the supplied titles and "
        "snippets only. Use each candidate's URL as a `sources[].url` and mark "
        "`reliability` honestly based on the source domain.\n\n"
        f"Candidates (JSON):\n```json\n{json.dumps(candidates, indent=2)}\n```\n"
    )
    return await run_agent(AgentRole.RESEARCH, user, system_prompt=system)
