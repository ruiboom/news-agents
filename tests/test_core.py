"""Offline tests for core modules — no network, no API key needed."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from newsroom.handoff import HandoffRejected, parse_handoff
from newsroom.schemas import (
    AgentRole,
    ArticleTemplate,
    Draft,
    HomepageSlot,
    Priority,
    QAResult,
    QAVerdict,
    ResearchPacket,
    Source,
    Story,
    StoryFormat,
    StoryStatus,
    Subedit,
)
from newsroom.state import StateError, StoryStore


def _sample_packet() -> dict:
    return {
        "working_headline": "Open-source browser ships privacy update",
        "summary": "Two sentence summary.",
        "why_it_matters": "Privacy-minded users get a meaningful default.",
        "key_facts": ["Fact A", "Fact B"],
        "open_questions": [],
        "sources": [
            {"title": "Release notes", "url": "https://example.com/notes",
             "type": "primary", "reliability": "high",
             "published_at": "2026-04-24T08:00:00Z"}
        ],
        "freshness": "within_12h",
        "confidence": 0.9,
        "recommendation": "pitch",
    }


def test_research_packet_validates():
    p = ResearchPacket.model_validate(_sample_packet())
    assert p.confidence == 0.9
    assert p.sources[0].type == "primary"


def test_research_packet_requires_source():
    bad = _sample_packet()
    bad["sources"] = []
    with pytest.raises(Exception):
        ResearchPacket.model_validate(bad)


def test_story_round_trip(tmp_path: Path):
    store = StoryStore(tmp_path)
    story = Story(
        story_id="tech-2026-04-24-test",
        section="technology",
        slug="test-story",
        format=StoryFormat.STANDARD_NEWS,
        priority=Priority.MEDIUM,
        research_packet=_sample_packet(),
    )
    store.create(story)
    loaded = store.load("tech-2026-04-24-test")
    assert loaded.status == StoryStatus.PITCHED
    assert loaded.research_packet.confidence == 0.9


def test_state_machine_enforces_role(tmp_path: Path):
    store = StoryStore(tmp_path)
    story = Story(story_id="x", section="tech", slug="x", research_packet=_sample_packet())
    store.create(story)

    # Writer cannot move pitched->selected
    with pytest.raises(StateError):
        store.transition("x", StoryStatus.SELECTED, AgentRole.WRITER)

    # Editor can
    store.transition("x", StoryStatus.SELECTED, AgentRole.EDITOR)
    store.transition("x", StoryStatus.ASSIGNED, AgentRole.EDITOR)

    # Writer can draft
    store.attach("x", "draft", {
        "headline_suggestion": "h", "standfirst": "s", "body": "b", "fact_queries": []
    }, AgentRole.WRITER)
    store.transition("x", StoryStatus.DRAFTED, AgentRole.WRITER)

    # Publisher cannot publish a drafted story (must be approved)
    with pytest.raises(StateError):
        store.transition("x", StoryStatus.PUBLISHED, AgentRole.PUBLISHER)


def test_handoff_parses_fenced_json():
    text = """Here is my output:

```json
{
  "status": "ready",
  "agent": "writer",
  "story_id": "tech-2026-04-24-01",
  "next_recommended_agent": "subeditor",
  "output": {"headline_suggestion": "Hi", "standfirst": "x", "body": "y", "fact_queries": []},
  "risks": [],
  "notes_for_next_agent": ""
}
```
"""
    parsed = parse_handoff(text)
    assert parsed.envelope.agent == AgentRole.WRITER
    assert parsed.envelope.status.value == "ready"


def test_handoff_rejects_missing_fields():
    text = '```json\n{"status": "ready"}\n```'
    with pytest.raises(HandoffRejected):
        parse_handoff(text)


def test_qa_result_accepts_verdict():
    q = QAResult(verdict=QAVerdict.PASS, confidence=0.95, issues=[], required_fixes=[])
    assert q.verdict == QAVerdict.PASS
