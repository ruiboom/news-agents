"""Editor-in-Chief: commissioning and approval decisions."""
from __future__ import annotations

import json
from typing import Any

from newsroom.agents.base import load_house_style, load_prompt, run_agent
from newsroom.handoff import ParsedHandoff
from newsroom.schemas import AgentRole


def _system() -> str:
    return load_prompt("editor") + "\n\n## House style\n\n" + load_house_style()


async def commission(pitches_by_beat: dict[str, list[dict[str, Any]]], thresholds: dict) -> ParsedHandoff:
    """Given pitches per beat, return commissioning decisions.

    Every pitch is stamped with a stable `pitch_id` (e.g. `technology-0`) before
    the Editor sees it so the orchestrator can reliably resolve commissions back
    to packets. The Editor MUST echo the pitch_id in each selection.

    Expected output shape on envelope.output:
      {
        "selected": [
          {
            "pitch_id": "technology-0",
            "slug_hint": "kebab-case-idea",
            "format": "standard_news|news_brief|explainer|roundup|live_update",
            "priority": "low|medium|high",
            "editor_assignment": {
              "angle": "...", "target_length": 700, "tone_notes": "...",
              "deadline": "ISO8601", "format": "standard_news"
            }
          }, ...
        ],
        "held": [ { "pitch_id": "technology-1", "reason": "..." } ],
        "edition_notes": "short string"
      }
    """
    # Stamp pitch_id on every pitch so we can resolve it back regardless of the
    # Editor's final JSON shape.
    stamped: dict[str, list[dict[str, Any]]] = {}
    for beat, pitches in pitches_by_beat.items():
        stamped[beat] = []
        for i, p in enumerate(pitches):
            clone = dict(p)
            clone["pitch_id"] = f"{beat}-{i}"
            clone["beat"] = beat
            stamped[beat].append(clone)

    pitches_blob = json.dumps(stamped, indent=2, default=str)
    thresholds_blob = json.dumps(thresholds, indent=2)
    user = (
        "You are commissioning today's edition.\n\n"
        "Pitches by beat (each has a stable `pitch_id` — echo it back in your selection):\n```json\n"
        f"{pitches_blob}\n```\n\n"
        "Editorial thresholds:\n```json\n"
        f"{thresholds_blob}\n```\n\n"
        "Tasks:\n"
        "1. Reject any pitch with confidence < 0.75 (put in `held` with `pitch_id` + `reason`).\n"
        "2. Dedupe pitches whose working_headline or topic overlap across beats.\n"
        "3. Balance the edition across beats; prefer primary-source-backed stories.\n"
        "4. For each commissioned pitch, include: `pitch_id` (exact match), `slug_hint` (kebab-case), `format` (one of: standard_news, news_brief, explainer, roundup, live_update), `priority` (one of: low, medium, high — NOT integers), and an `editor_assignment` object with angle, target_length, tone_notes, deadline.\n\n"
        "Return a single JSON code block. The `output` object MUST use the key `\"selected\"` (not `commissioned`) for the list of chosen pitches.\n\n"
        "Example minimal output:\n"
        "```json\n"
        "{\n"
        "  \"status\": \"ready\",\n"
        "  \"agent\": \"editor\",\n"
        "  \"story_id\": null,\n"
        "  \"next_recommended_agent\": \"writer\",\n"
        "  \"output\": {\n"
        "    \"selected\": [\n"
        "      {\n"
        "        \"pitch_id\": \"technology-0\",\n"
        "        \"slug_hint\": \"some-kebab-slug\",\n"
        "        \"format\": \"standard_news\",\n"
        "        \"priority\": \"high\",\n"
        "        \"editor_assignment\": {\"angle\": \"...\", \"target_length\": 700, \"tone_notes\": \"...\", \"deadline\": \"2026-04-24T18:00:00Z\", \"format\": \"standard_news\"}\n"
        "      }\n"
        "    ],\n"
        "    \"held\": [{\"pitch_id\": \"technology-1\", \"reason\": \"duplicate of technology-0\"}],\n"
        "    \"edition_notes\": \"brief notes\"\n"
        "  },\n"
        "  \"risks\": [], \"notes_for_next_agent\": \"\"\n"
        "}\n"
        "```"
    )
    return await run_agent(AgentRole.EDITOR, user, system_prompt=_system())


async def approve(story_json: dict[str, Any], qa_json: dict[str, Any]) -> ParsedHandoff:
    """Given a QA-passed story, return approve/send-back decision.

    Expected output:
      { "decision": "approve" | "send_back", "notes": "...",
        "chosen_headline": "...", "chosen_subhead": "..." }
    """
    user = (
        "Review this story for final approval.\n\n"
        "Story package:\n```json\n"
        f"{json.dumps(story_json, indent=2, default=str)}\n```\n\n"
        "QA verdict:\n```json\n"
        f"{json.dumps(qa_json, indent=2, default=str)}\n```\n\n"
        "Decision rules:\n"
        "- If QA is PASS or PASS_WITH_MINOR_FIXES, you MUST approve. Minor fixes the Publisher applies (frontmatter, headline binding, citation tweaks) are not blockers.\n"
        "- Only return send_back if QA is BLOCK on a substantive factual issue, or if the headline directly contradicts the body's certainty.\n"
        "- Do not send back over stylistic preferences, length overruns, or hedging questions — those are advisory.\n\n"
        "Required output shape — emit `decision` as the EXACT lowercase string `\"approve\"` or `\"send_back\"`:\n"
        "```json\n"
        "{\n"
        "  \"status\": \"ready\",\n"
        "  \"agent\": \"editor\",\n"
        "  \"story_id\": \"<story_id>\",\n"
        "  \"next_recommended_agent\": \"publisher\",\n"
        "  \"output\": {\n"
        "    \"decision\": \"approve\",\n"
        "    \"chosen_headline\": \"<one of subedit.headline_options>\",\n"
        "    \"chosen_subhead\": \"<one of subedit.subhead_options>\",\n"
        "    \"notes\": \"brief rationale\"\n"
        "  },\n"
        "  \"risks\": [], \"notes_for_next_agent\": \"\"\n"
        "}\n"
        "```\n"
        "Do NOT use uppercase (`APPROVED`), do NOT use other words (`ship`, `publish`, `go`)."
    )
    return await run_agent(AgentRole.EDITOR, user, system_prompt=_system())
