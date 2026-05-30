"""Handoff wrapper validation (spec §14).

Agents return free-form Claude replies. The orchestrator uses the helpers
here to extract and validate the JSON envelope, rejecting malformed
handoffs before they enter the state machine.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from newsroom.schemas import HandoffEnvelope

_JSON_BLOCK = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.MULTILINE)
_LAST_JSON_OBJECT = re.compile(r"\{[\s\S]*\}")


class HandoffRejected(Exception):
    """Raised when an agent's reply cannot be parsed or fails schema checks."""


@dataclass
class ParsedHandoff:
    envelope: HandoffEnvelope
    raw_json: dict[str, Any]


def extract_json(text: str) -> dict[str, Any]:
    """Pull the last fenced JSON block, or the last {...} object, from agent output."""
    blocks = _JSON_BLOCK.findall(text or "")
    candidates = [b.strip() for b in blocks if b.strip()]
    if not candidates:
        m = _LAST_JSON_OBJECT.search(text or "")
        if m:
            candidates = [m.group(0)]
    if not candidates:
        raise HandoffRejected("no JSON object found in agent reply")

    last_error: Exception | None = None
    for blob in reversed(candidates):
        try:
            return json.loads(blob)
        except json.JSONDecodeError as e:
            last_error = e
            continue
    raise HandoffRejected(f"could not decode JSON: {last_error}")


def parse_handoff(text: str) -> ParsedHandoff:
    raw = extract_json(text)
    try:
        env = HandoffEnvelope.model_validate(raw)
    except ValidationError as e:
        raise HandoffRejected(f"envelope failed validation: {e}") from e
    return ParsedHandoff(envelope=env, raw_json=raw)


def rejection_message(reason: str) -> str:
    """Feedback to send back to an agent when their handoff is rejected."""
    return (
        "Your previous reply was rejected because it did not conform to the handoff "
        f"contract. Reason: {reason}\n\n"
        "Please re-emit ONLY a single JSON code block with the full wrapper:\n"
        '```json\n{"status": "ready", "agent": "...", "story_id": "...", '
        '"next_recommended_agent": "...", "output": {...}, "risks": [], '
        '"notes_for_next_agent": ""}\n```'
    )
