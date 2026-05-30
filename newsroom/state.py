"""Story persistence and lifecycle state machine (spec §8).

- One JSON file per story at {stories_dir}/{story_id}.json.
- Only the named role may perform each transition (§7, §8).
- Every attach() call appends to an immutable history array.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from newsroom.schemas import (
    AgentRole,
    Draft,
    EditorialBrief,
    Layout,
    Publication,
    QAResult,
    ResearchPacket,
    Story,
    StoryStatus,
    Subedit,
    Visuals,
)

_SECTION_MODELS = {
    "research_packet": ResearchPacket,
    "editor_assignment": EditorialBrief,
    "draft": Draft,
    "subedit": Subedit,
    "visuals": Visuals,
    "layout": Layout,
    "qa": QAResult,
    "publication": Publication,
}

# role -> allowed (from_state -> to_state) transitions
_TRANSITIONS: dict[AgentRole, dict[StoryStatus, StoryStatus]] = {
    AgentRole.EDITOR: {
        StoryStatus.PITCHED: StoryStatus.SELECTED,
        StoryStatus.SELECTED: StoryStatus.ASSIGNED,
        StoryStatus.QA_PASSED: StoryStatus.APPROVED,
        StoryStatus.QA_BLOCKED: StoryStatus.ASSIGNED,  # send back for fixes
        StoryStatus.PUBLISHED: StoryStatus.UPDATED,    # editor triggers live-update flow
    },
    AgentRole.RESEARCH: {
        StoryStatus.ASSIGNED: StoryStatus.RESEARCH_READY,
    },
    AgentRole.WRITER: {
        StoryStatus.ASSIGNED: StoryStatus.DRAFTED,
        StoryStatus.RESEARCH_READY: StoryStatus.DRAFTED,
    },
    AgentRole.SUBEDITOR: {
        StoryStatus.DRAFTED: StoryStatus.SUBEDITED,
        StoryStatus.QA_BLOCKED: StoryStatus.SUBEDITED,  # after applying minor fixes
    },
    AgentRole.PICTURE_EDITOR: {
        StoryStatus.SUBEDITED: StoryStatus.VISUALS_READY,
    },
    AgentRole.LAYOUT_DESIGNER: {
        StoryStatus.SUBEDITED: StoryStatus.LAYOUT_READY,
        StoryStatus.VISUALS_READY: StoryStatus.LAYOUT_READY,
    },
    AgentRole.QA: {
        StoryStatus.LAYOUT_READY: StoryStatus.QA_PASSED,
        # BLOCK goes via a dedicated helper (block_story) since it also implies rollback
    },
    AgentRole.PUBLISHER: {
        StoryStatus.APPROVED: StoryStatus.PUBLISHED,
        StoryStatus.UPDATED: StoryStatus.PUBLISHED,
    },
}


class StateError(Exception):
    """Raised when a transition or attachment is disallowed."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StoryStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, story_id: str) -> Path:
        return self.root / f"{story_id}.json"

    def exists(self, story_id: str) -> bool:
        return self._path(story_id).exists()

    def load(self, story_id: str) -> Story:
        p = self._path(story_id)
        if not p.exists():
            raise StateError(f"no such story: {story_id}")
        return Story.model_validate_json(p.read_text())

    def save(self, story: Story) -> None:
        story.updated_at = _now()
        self._path(story.story_id).write_text(story.model_dump_json(indent=2))

    def list_ids(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.json"))

    def create(self, story: Story) -> Story:
        if self.exists(story.story_id):
            raise StateError(f"story already exists: {story.story_id}")
        story.history.append({"at": _now(), "event": "created", "status": story.status.value})
        self.save(story)
        return story

    def transition(self, story_id: str, to: StoryStatus, by: AgentRole, note: str = "") -> Story:
        story = self.load(story_id)
        allowed = _TRANSITIONS.get(by, {}).get(story.status)
        if allowed is None or allowed != to:
            raise StateError(
                f"illegal transition: {by.value} cannot move {story.story_id} "
                f"from {story.status.value} to {to.value}"
            )
        previous = story.status
        story.status = to
        story.history.append({
            "at": _now(),
            "event": "transition",
            "from": previous.value,
            "to": to.value,
            "by": by.value,
            "note": note,
        })
        self.save(story)
        return story

    def block(self, story_id: str, reason: str) -> Story:
        """QA-driven BLOCK from layout_ready -> qa_blocked."""
        story = self.load(story_id)
        if story.status != StoryStatus.LAYOUT_READY:
            raise StateError(
                f"cannot block from state {story.status.value}; only layout_ready is valid"
            )
        story.status = StoryStatus.QA_BLOCKED
        story.history.append({
            "at": _now(),
            "event": "blocked_by_qa",
            "reason": reason,
        })
        self.save(story)
        return story

    def attach(self, story_id: str, section: str, payload: dict[str, Any], by: AgentRole) -> Story:
        """Attach a stage output (research_packet, draft, subedit, ...) to the story.

        Appends to history. Does not itself transition state — caller also calls
        transition() if applicable. This separation lets us store partial output
        even if the following transition fails validation.
        """
        story = self.load(story_id)
        if section not in _SECTION_MODELS:
            raise StateError(f"unknown story section: {section}")
        model_cls = _SECTION_MODELS[section]
        try:
            coerced = model_cls.model_validate(payload)
        except Exception as e:
            raise StateError(f"payload for {section} failed validation: {e}") from e
        setattr(story, section, coerced)
        story.history.append({
            "at": _now(),
            "event": "attach",
            "section": section,
            "by": by.value,
        })
        self.save(story)
        return story

    def archive(self, story_id: str) -> Story:
        story = self.load(story_id)
        story.status = StoryStatus.ARCHIVED
        story.history.append({"at": _now(), "event": "archived"})
        self.save(story)
        return story
