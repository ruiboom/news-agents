"""Tests for the 11-quick-wins batch. All offline — no network, no API key."""
from __future__ import annotations

from pathlib import Path

import pytest

from newsroom.agents.base import model_for
from newsroom.audit import AuditLog
from newsroom.orchestrator import (
    _coerce_format,
    _coerce_priority,
    _normalise_section,
    _normalise_title,
    _prepare_pitches,
    _resolve_packet,
    _step_subeditor,
)
from newsroom.schemas import AgentRole, Priority, Story, StoryFormat, StoryStatus
from newsroom.state import StoryStore


# ---------- #9 per-agent model override ----------

def test_model_resolution_default():
    """No env vars → returns the default model."""
    import os
    for k in list(os.environ.keys()):
        if k.startswith("NEWSROOM_") and k.endswith("_MODEL"):
            del os.environ[k]
    os.environ.pop("NEWSROOM_MODEL", None)
    assert model_for(AgentRole.WRITER) == "gemma4:31b"


def test_model_resolution_global_override(monkeypatch):
    monkeypatch.setenv("NEWSROOM_MODEL", "claude-haiku-global")
    assert model_for(AgentRole.WRITER) == "claude-haiku-global"


def test_model_resolution_per_role_beats_global(monkeypatch):
    monkeypatch.setenv("NEWSROOM_MODEL", "claude-global")
    monkeypatch.setenv("NEWSROOM_WRITER_MODEL", "claude-haiku-writer")
    assert model_for(AgentRole.WRITER) == "claude-haiku-writer"
    assert model_for(AgentRole.EDITOR) == "claude-global"


# ---------- #3 + #4 + #8 pre-commission filter ----------

def _mk_pitch(title: str, confidence: float = 0.9) -> dict:
    return {
        "working_headline": title,
        "summary": "s", "why_it_matters": "w",
        "key_facts": ["f"],
        "sources": [{"title": "T", "url": "https://x.com", "type": "primary",
                     "reliability": "high", "published_at": "2026-04-24T08:00:00Z"}],
        "freshness": "within_24h",
        "confidence": confidence,
        "recommendation": "pitch",
    }


def test_prepare_pitches_drops_below_confidence(tmp_path: Path):
    audit = AuditLog(tmp_path)
    pitches = {"technology": [
        _mk_pitch("High conf story", 0.9),
        _mk_pitch("Low conf story", 0.6),
    ]}
    kept, held = _prepare_pitches(pitches, {"pitch": {"min_confidence": 0.75}}, None, audit)
    assert len(kept["technology"]) == 1
    assert kept["technology"][0]["working_headline"] == "High conf story"
    assert len(held) == 1
    assert "below threshold" in held[0]["reason"]


def test_prepare_pitches_dedupes_across_beats(tmp_path: Path):
    audit = AuditLog(tmp_path)
    pitches = {
        "technology": [_mk_pitch("New browser launches privacy tools", 0.9)],
        "business":   [_mk_pitch("New Browser Launches Privacy Tools!", 0.85)],
    }
    kept, held = _prepare_pitches(pitches, {"pitch": {"min_confidence": 0.75}}, None, audit)
    total_kept = sum(len(v) for v in kept.values())
    assert total_kept == 1
    assert len(held) == 1
    assert "duplicate" in held[0]["reason"]


def test_prepare_pitches_respects_max_per_beat(tmp_path: Path):
    audit = AuditLog(tmp_path)
    pitches = {"technology": [
        _mk_pitch("A", 0.95),
        _mk_pitch("B", 0.90),
        _mk_pitch("C", 0.85),
        _mk_pitch("D", 0.80),
    ]}
    kept, held = _prepare_pitches(pitches, {"pitch": {"min_confidence": 0.75}}, 2, audit)
    assert len(kept["technology"]) == 2
    assert [p["working_headline"] for p in kept["technology"]] == ["A", "B"]
    assert len(held) == 2
    assert all("max_per_beat" in h["reason"] for h in held)


def test_normalise_title_collapses_punctuation_and_stopwords():
    a = _normalise_title("The Quick BROWN fox, jumps!!")
    b = _normalise_title("quick brown fox jumps")
    assert a == b


# ---------- editor commission parser tolerance ----------

def _filtered(headline: str = "Hello story"):
    return {"technology": [{
        "working_headline": headline, "summary": "s", "why_it_matters": "w",
        "sources": [{"title": "t", "url": "https://x", "type": "primary",
                     "reliability": "high"}],
        "freshness": "within_24h", "confidence": 0.9, "recommendation": "pitch",
        "pitch_id": "technology-0", "beat": "technology",
    }]}


def test_resolve_packet_by_pitch_id():
    filt = _filtered()
    beat, packet = _resolve_packet({"pitch_id": "technology-0"}, filt)
    assert beat == "technology"
    assert packet is not None
    assert packet["working_headline"] == "Hello story"


def test_resolve_packet_by_beat_and_index():
    filt = _filtered()
    beat, packet = _resolve_packet({"beat": "technology", "pitch_index": 0}, filt)
    assert beat == "technology"
    assert packet is not None


def test_resolve_packet_by_headline_fallback():
    filt = _filtered("My hello story")
    beat, packet = _resolve_packet({"working_headline": "  my hello story  "}, filt)
    assert beat == "technology"
    assert packet is not None


def test_resolve_packet_returns_none_when_unresolvable():
    filt = _filtered()
    beat, packet = _resolve_packet({"random": "junk"}, filt)
    assert packet is None


def test_priority_accepts_integer():
    assert _coerce_priority(1) == Priority.HIGH
    assert _coerce_priority(2) == Priority.MEDIUM
    assert _coerce_priority(3) == Priority.LOW
    assert _coerce_priority(99) == Priority.LOW


def test_priority_accepts_string():
    assert _coerce_priority("high") == Priority.HIGH
    assert _coerce_priority("LOW") == Priority.LOW
    assert _coerce_priority("garbage") == Priority.MEDIUM


def test_format_coerce_unknown_defaults_to_standard():
    assert _coerce_format("explainer") == StoryFormat.EXPLAINER
    assert _coerce_format("nope") == StoryFormat.STANDARD_NEWS
    assert _coerce_format(None) == StoryFormat.STANDARD_NEWS


def test_normalise_section_strips_slash():
    cfg = {"beats": [{"id": "technology"}, {"id": "business"}]}
    assert _normalise_section("Technology / Security", cfg) == "technology"
    assert _normalise_section("business", cfg) == "business"
    assert _normalise_section("Weather", cfg) == "weather"


# ---------- editor approval is case-insensitive ----------

@pytest.mark.asyncio
@pytest.mark.parametrize("decision_value,expect_approved", [
    ("approve", True),
    ("APPROVED", True),
    ("Approve", True),
    ("ship", True),
    ("publish", True),
    ("send_back", False),
    ("REJECT", False),
    ("", False),
])
async def test_editor_approve_case_insensitive(tmp_path: Path, monkeypatch, decision_value, expect_approved):
    from newsroom.orchestrator import _step_approve

    store = StoryStore(tmp_path / "stories")
    audit = AuditLog(tmp_path / "logs")
    story = Story(
        story_id="x-2026-04-25-approve",
        section="technology",
        slug="approve-test",
        format=StoryFormat.STANDARD_NEWS,
        status=StoryStatus.QA_PASSED,
    )
    store.create(story)
    from newsroom.schemas import StoryStatus as SS

    async def fake_approve(story_dict, qa_dict):
        class Env:
            output = {"decision": decision_value, "chosen_headline": "H", "notes": "test"}
        class H:
            envelope = Env()
        return H()

    from newsroom.agents import editor as ed_mod
    monkeypatch.setattr(ed_mod, "approve", fake_approve)

    result = await _step_approve(story.story_id, store, audit, qa_out={"verdict": "PASS"})
    if expect_approved:
        assert result is not None
        assert store.load(story.story_id).status == SS.APPROVED
    else:
        assert result is None
        # Story stays at QA_PASSED, not transitioned
        assert store.load(story.story_id).status == SS.QA_PASSED


# ---------- #10 fact-query gate ----------

@pytest.mark.asyncio
async def test_subeditor_flags_but_does_not_block_on_fact_queries(tmp_path: Path, monkeypatch):
    """Unverified facts now flag-and-pass (audit event + unverified frontmatter),
    not hard-block. The Subeditor must still be called."""
    store = StoryStore(tmp_path / "stories")
    audit = AuditLog(tmp_path / "logs")
    story = Story(
        story_id="tech-2026-04-24-flag",
        section="technology",
        slug="flag",
        format=StoryFormat.STANDARD_NEWS,
        status=StoryStatus.DRAFTED,
        draft={
            "headline_suggestion": "H", "standfirst": "S", "body": "B",
            "fact_queries": ["Need to confirm rollout timing"],
        },
    )
    store.create(story)

    called = {"count": 0}

    async def fake_edit(story_dict, required_fixes=None):
        called["count"] += 1
        class FakeEnv:
            output = {
                "edited_body": "Edited body.",
                "headline_options": ["A headline", "B headline", "C headline"],
                "subhead_options": ["sub A", "sub B"],
                "homepage_teaser": "Teaser.",
                "style_flags": [],
            }
        class FakeHandoff:
            envelope = FakeEnv()
        return FakeHandoff()

    from newsroom.agents import subeditor as sub_mod
    monkeypatch.setattr(sub_mod, "edit", fake_edit)

    ok = await _step_subeditor(story.story_id, store, audit)
    assert ok is True
    assert called["count"] == 1
    assert store.load(story.story_id).status == StoryStatus.SUBEDITED


def test_unverified_claims_land_in_frontmatter(tmp_path: Path, monkeypatch):
    """CMS writer should lift draft.fact_queries into `unverified` frontmatter."""
    import os
    from newsroom.tools import cms

    monkeypatch.setenv("NEWSROOM_SITE_DIR", str(tmp_path / "site"))
    story = {
        "story_id": "x-2026-04-24-u",
        "section": "technology",
        "slug": "unverified-test",
        "format": "standard_news",
        "draft": {
            "headline_suggestion": "H", "standfirst": "S", "body": "body text",
            "fact_queries": ["Need to confirm rollout date", "Source for pricing unclear"],
        },
        "subedit": {
            "edited_body": "Body text.",
            "headline_options": ["Final headline"],
            "homepage_teaser": "teaser",
        },
        "research_packet": {
            "sources": [{"title": "T", "url": "https://x.com", "type": "primary", "reliability": "high"}],
        },
    }
    path = cms.write_article(story, {"chosen_headline": "Final headline"})
    text = path.read_text()
    assert "unverified:" in text
    assert "Need to confirm rollout date" in text
    assert "Source for pricing unclear" in text
