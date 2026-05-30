"""End-to-end edition orchestrator.

Flow (see spec §5):
  1. Research each beat (serial — parallel claude CLI subprocesses are fragile).
  2. Editor commissions stories across all pitches.
  3. For each commissioned story, run Writer → Subeditor → Picture Editor
     → Layout Designer → QA → Editor approval → Publisher.
  4. Python writes the Markdown + frontmatter into the Astro content collection.
  5. Audit log captures every step.

Usage:
  python -m newsroom.orchestrator --beats world,technology --time-window 24h
"""
from __future__ import annotations

import argparse
import asyncio
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import ValidationError
from slugify import slugify

from newsroom.agents import editor, layout_designer, picture_editor, publisher, qa, research, subeditor, writer
from newsroom.audit import AuditLog
from newsroom.broadcast import set_broadcaster
from newsroom.handoff import HandoffRejected
from newsroom.schemas import (
    AgentRole,
    HandoffStatus,
    HomepageSlot,
    Priority,
    Publication,
    Story,
    StoryFormat,
    StoryStatus,
)
from newsroom.state import StateError, StoryStore
from newsroom.tools import cms, unsplash
from newsroom.tools.web import fetch_article

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"


# ---------- helpers ----------

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _bcast(audit: AuditLog, agent: str, story_id: str | None) -> None:
    """Route in-flight agent events to the audit log for UI consumption."""
    def fn(event: str, **data: Any) -> None:
        audit.emit(event, agent=agent, story_id=story_id, **data)
    set_broadcaster(fn)


def _load_yaml(path: Path) -> dict[str, Any]:
    return yaml.safe_load(path.read_text()) or {}


def _beat_config(beats_cfg: dict[str, Any], beat_id: str) -> dict[str, Any]:
    for b in beats_cfg.get("beats", []):
        if b.get("id") == beat_id:
            return b
    return {"id": beat_id, "section_prefix": beat_id[:4], "description": ""}


def _make_story_id(section_prefix: str, slug_hint: str, existing: set[str]) -> str:
    date = datetime.now().strftime("%Y-%m-%d")
    base = slugify(slug_hint)[:40] or "story"
    candidate = f"{section_prefix}-{date}-{base}"
    if candidate not in existing:
        return candidate
    i = 2
    while f"{candidate}-{i}" in existing:
        i += 1
    return f"{candidate}-{i}"


def _image_query_from(story: Story) -> str:
    subedit = story.subedit
    if subedit and subedit.headline_options:
        return subedit.headline_options[0]
    if story.draft:
        return story.draft.headline_suggestion
    if story.research_packet:
        return story.research_packet.working_headline
    return story.slug


def _resolve_packet(commission_item: dict[str, Any],
                    filtered_pitches: dict[str, list[dict]]) -> tuple[str, dict | None]:
    """Match an Editor's commission entry back to its research packet.

    Tries in order: explicit `pitch_id`, `beat`+`pitch_index`, `working_headline` match.
    Returns (beat, packet) or (beat, None) if unresolved.
    """
    pitch_id = commission_item.get("pitch_id")
    if isinstance(pitch_id, str) and "-" in pitch_id:
        # format: "{beat}-{index}"
        beat, _, idx = pitch_id.rpartition("-")
        pitches = filtered_pitches.get(beat)
        if pitches is not None:
            try:
                return beat, pitches[int(idx)]
            except (ValueError, IndexError):
                pass

    beat = commission_item.get("beat")
    pitch_index = commission_item.get("pitch_index")
    if beat and isinstance(pitch_index, int):
        pitches = filtered_pitches.get(beat, [])
        if 0 <= pitch_index < len(pitches):
            return beat, pitches[pitch_index]

    # Fuzzy fallback: match on working_headline across all beats
    target = (commission_item.get("working_headline") or "").strip().lower()
    if target:
        for b, pitches in filtered_pitches.items():
            for p in pitches:
                if (p.get("working_headline") or "").strip().lower() == target:
                    return b, p

    # Last resort — first beat in the commission, first pitch
    return commission_item.get("beat", next(iter(filtered_pitches), "")), None


def _normalise_section(raw: str, beats_cfg: dict) -> str:
    """Map 'Technology / Security' → 'technology'; fall back to known beat ids."""
    if not raw:
        return "misc"
    s = raw.split("/")[0].strip().lower().replace(" ", "_")
    known = {b.get("id") for b in beats_cfg.get("beats", [])}
    return s if s in known else (raw.split("/")[0].strip().lower() or "misc")


def _coerce_format(raw: Any) -> StoryFormat:
    if isinstance(raw, str):
        try:
            return StoryFormat(raw)
        except ValueError:
            pass
    return StoryFormat.STANDARD_NEWS


def _coerce_priority(raw: Any) -> Priority:
    if isinstance(raw, int):
        return {1: Priority.HIGH, 2: Priority.MEDIUM}.get(raw, Priority.LOW)
    if isinstance(raw, str):
        s = raw.strip().lower()
        try:
            return Priority(s)
        except ValueError:
            if s in {"1", "high", "top"}:
                return Priority.HIGH
            if s in {"3", "low", "minor"}:
                return Priority.LOW
    return Priority.MEDIUM


def _normalise_title(title: str) -> str:
    """Cheap dedup key: lowercase, strip punctuation, collapse whitespace, drop stop words."""
    import re
    t = (title or "").lower()
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    stop = {"a", "an", "the", "of", "for", "and", "or", "to", "in", "on", "by", "with", "as", "is", "are"}
    words = [w for w in t.split() if w not in stop]
    return " ".join(words)


def _prepare_pitches(
    pitches_by_beat: dict[str, list[dict]],
    thresholds: dict,
    max_per_beat: int | None,
    audit: AuditLog,
) -> tuple[dict[str, list[dict]], list[dict]]:
    """Apply quality + dedup + max-per-beat filters before Editor sees pitches.

    Returns (kept, held). `kept` is a new pitches_by_beat with filtered lists;
    `held` is a flat list of {beat, pitch, reason} for each dropped pitch.
    """
    min_conf = (thresholds.get("pitch") or {}).get("min_confidence", 0.75)
    held: list[dict] = []
    kept: dict[str, list[dict]] = {}
    seen_titles: dict[str, tuple[str, int]] = {}  # normalised title -> (beat, index in kept[beat])

    for beat, pitches in pitches_by_beat.items():
        # Sort per beat by confidence desc so dedup keeps the strongest
        ordered = sorted(pitches, key=lambda p: p.get("confidence", 0.0), reverse=True)
        keep_for_beat: list[dict] = []
        for p in ordered:
            conf = p.get("confidence", 0.0) or 0.0
            if conf < min_conf:
                held.append({"beat": beat, "pitch": p, "reason": f"confidence {conf} below threshold {min_conf}"})
                continue
            title_key = _normalise_title(p.get("working_headline") or p.get("summary", ""))
            if title_key and title_key in seen_titles:
                other_beat, _ = seen_titles[title_key]
                held.append({"beat": beat, "pitch": p, "reason": f"duplicate of earlier pitch in beat={other_beat}"})
                continue
            keep_for_beat.append(p)
            if title_key:
                seen_titles[title_key] = (beat, len(keep_for_beat) - 1)
            if max_per_beat is not None and len(keep_for_beat) >= max_per_beat:
                # Remainder of this beat's pitches are surplus
                for extra in ordered[len(keep_for_beat):]:
                    held.append({"beat": beat, "pitch": extra, "reason": f"exceeded max_per_beat={max_per_beat}"})
                break
        kept[beat] = keep_for_beat

    audit.emit("pitches_prefiltered",
               kept=sum(len(v) for v in kept.values()),
               held=len(held),
               reasons_sample=[h["reason"] for h in held[:5]])
    return kept, held


def _slot_counts(store: StoryStore) -> dict[str, int]:
    counts: dict[str, int] = {}
    for sid in store.list_ids():
        s = store.load(sid)
        if s.layout and s.status in {StoryStatus.LAYOUT_READY, StoryStatus.QA_PASSED, StoryStatus.APPROVED, StoryStatus.PUBLISHED}:
            slot = s.layout.homepage_slot.value if hasattr(s.layout.homepage_slot, "value") else s.layout.homepage_slot
            counts[slot] = counts.get(slot, 0) + 1
    return counts


async def _run_beat_research(beat_id: str, beats_cfg: dict, time_window: str, audit: AuditLog) -> tuple[str, list[dict]]:
    cfg = _beat_config(beats_cfg, beat_id)
    _bcast(audit, "research", None)
    audit.agent_call_start("research", None, f"beat={beat_id} window={time_window}")
    try:
        handoff = await research.pitch(beat_id, time_window=time_window, beat_description=cfg.get("description", ""))
        audit.agent_call_end("research", None, True)
        pitches = handoff.envelope.output.get("pitches", []) or []
        audit.emit("research_pitches", beat=beat_id, count=len(pitches))
        return beat_id, pitches
    except Exception as e:
        audit.agent_call_end("research", None, False, detail=str(e))
        audit.error(f"research:{beat_id}", str(e))
        return beat_id, []


# ---------- main flow ----------

async def run_edition(
    beats: list[str] | None = None,
    time_window: str = "24h",
    dry_run: bool = False,
    max_stories: int | None = None,
    max_per_beat: int | None = None,
) -> dict[str, Any]:
    load_dotenv()
    beats_cfg = _load_yaml(CONFIG_DIR / "beats.yaml")
    thresholds = _load_yaml(CONFIG_DIR / "thresholds.yaml")
    edition_cfg = beats_cfg.get("edition", {}) or {}
    beats = beats or edition_cfg.get("default_beats", [])
    if max_stories is None:
        max_stories = edition_cfg.get("max_stories_per_edition")
    if max_per_beat is None:
        max_per_beat = edition_cfg.get("max_stories_per_beat")

    store = StoryStore(os.environ.get("NEWSROOM_STORIES_DIR", ROOT / "stories"))
    audit = AuditLog(os.environ.get("NEWSROOM_LOGS_DIR", ROOT / "logs"))
    audit.emit("edition_start", beats=beats, time_window=time_window, dry_run=dry_run)

    # --- Phase 1: research (serial — parallel claude CLI subprocesses are fragile) ---
    pitches_by_beat: dict[str, list[dict]] = {}
    for b in beats:
        beat_id, pitches = await _run_beat_research(b, beats_cfg, time_window, audit)
        pitches_by_beat[beat_id] = pitches
    total_pitches = sum(len(v) for v in pitches_by_beat.values())
    audit.emit("research_complete", total_pitches=total_pitches)
    if total_pitches == 0:
        audit.emit("edition_end", reason="no_pitches", published=0)
        return {"edition_id": audit.edition_id, "published": 0, "reason": "no_pitches"}

    # --- Phase 1.5: pre-commission filter (confidence + dedup + per-beat cap) ---
    filtered_pitches, pre_held = _prepare_pitches(pitches_by_beat, thresholds, max_per_beat, audit)
    if sum(len(v) for v in filtered_pitches.values()) == 0:
        audit.emit("edition_end", reason="all_pitches_filtered", published=0, held=len(pre_held))
        return {"edition_id": audit.edition_id, "published": 0, "reason": "all_pitches_filtered", "held": len(pre_held)}

    # --- Phase 2: editor commissions ---
    _bcast(audit, "editor", None)
    audit.agent_call_start("editor", None, "commission")
    try:
        commission_handoff = await editor.commission(filtered_pitches, thresholds)
        audit.agent_call_end("editor", None, True)
    except Exception as e:
        audit.agent_call_end("editor", None, False, detail=str(e))
        audit.emit("edition_end", reason="commission_failed", published=0)
        return {"edition_id": audit.edition_id, "published": 0, "reason": "commission_failed"}

    out = commission_handoff.envelope.output or {}
    selected = out.get("selected") or out.get("commissioned") or []
    editor_held = out.get("held") or []
    if max_stories is not None and len(selected) > max_stories:
        audit.emit("commission_capped", requested=len(selected), cap=max_stories)
        selected = selected[:max_stories]
    audit.emit("commission_complete",
               selected=len(selected),
               editor_held=len(editor_held),
               prefilter_held=len(pre_held))

    # --- Phase 3: create stories ---
    story_ids: list[str] = []
    existing_ids = set(store.list_ids())
    for item in selected:
        beat, packet = _resolve_packet(item, filtered_pitches)
        if packet is None:
            audit.reject("editor", None, f"could not resolve packet for commission {item!r}")
            continue
        section = _normalise_section(item.get("section") or beat, beats_cfg)
        section_prefix = _beat_config(beats_cfg, beat).get("section_prefix", beat[:4])
        slug_hint = item.get("slug_hint") or packet.get("working_headline") or "untitled"
        story_id = _make_story_id(section_prefix, slug_hint, existing_ids)
        existing_ids.add(story_id)

        fmt = _coerce_format(item.get("format"))
        prio = _coerce_priority(item.get("priority"))

        try:
            story = Story(
                story_id=story_id,
                section=section,
                slug=slugify(slug_hint)[:60] or story_id,
                format=fmt,
                priority=prio,
                research_packet=packet,
                editor_assignment=item.get("editor_assignment"),
            )
            store.create(story)
            store.transition(story_id, StoryStatus.SELECTED, AgentRole.EDITOR)
            store.transition(story_id, StoryStatus.ASSIGNED, AgentRole.EDITOR)
            story_ids.append(story_id)
            audit.emit("story_commissioned", story_id=story_id, section=section, format=fmt.value)
        except (ValidationError, StateError) as e:
            audit.error("commission", str(e))
            continue

    # --- Phase 4: per-story pipeline ---
    published_count = 0
    for story_id in story_ids:
        try:
            ok = await _run_story_pipeline(story_id, store, audit, dry_run)
            if ok:
                published_count += 1
        except Exception as e:
            audit.error(f"pipeline:{story_id}", str(e))

    audit.emit("edition_end", published=published_count, commissioned=len(story_ids))
    return {
        "edition_id": audit.edition_id,
        "commissioned": len(story_ids),
        "published": published_count,
        "story_ids": story_ids,
    }


async def run_from_url(url: str, dry_run: bool = False, beat: str = "general") -> dict[str, Any]:
    """Inject a single user-supplied URL as a pitch and run the pipeline from
    Editor-commission onwards. Skips Research entirely.
    """
    load_dotenv()
    beats_cfg = _load_yaml(CONFIG_DIR / "beats.yaml")
    thresholds = _load_yaml(CONFIG_DIR / "thresholds.yaml")
    store = StoryStore(os.environ.get("NEWSROOM_STORIES_DIR", ROOT / "stories"))
    audit = AuditLog(os.environ.get("NEWSROOM_LOGS_DIR", ROOT / "logs"))
    audit.emit("edition_start", source="url", url=url, dry_run=dry_run)

    item = await fetch_article(url)
    if item is None:
        audit.emit("edition_end", reason="fetch_failed", url=url, published=0)
        return {"edition_id": audit.edition_id, "published": 0, "reason": "fetch_failed", "url": url}
    audit.emit("url_fetched", url=item["url"], title=item.get("title", "")[:120])

    packet = {
        "working_headline": item["title"],
        "summary": item.get("snippet") or item["title"],
        "why_it_matters": "User-flagged story of interest.",
        "key_facts": [item.get("snippet")] if item.get("snippet") else [],
        "open_questions": [],
        "sources": [{
            "title": item["title"],
            "url": item["url"],
            "type": "primary",
            "reliability": "medium",
            "published_at": item.get("published_at") or datetime.now(timezone.utc).isoformat(),
        }],
        "freshness": "within_24h",
        "confidence": 0.95,
        "recommendation": "pitch",
    }
    pitches_by_beat = {beat: [packet]}
    audit.emit("research_pitches", beat=beat, count=1, source="url")

    filtered_pitches, pre_held = _prepare_pitches(pitches_by_beat, thresholds, max_per_beat=1, audit=audit)
    if sum(len(v) for v in filtered_pitches.values()) == 0:
        audit.emit("edition_end", reason="all_pitches_filtered", published=0, held=len(pre_held))
        return {"edition_id": audit.edition_id, "published": 0, "reason": "all_pitches_filtered"}

    _bcast(audit, "editor", None)
    audit.agent_call_start("editor", None, "commission")
    try:
        commission_handoff = await editor.commission(filtered_pitches, thresholds)
        audit.agent_call_end("editor", None, True)
    except Exception as e:
        audit.agent_call_end("editor", None, False, detail=str(e))
        audit.emit("edition_end", reason="commission_failed", published=0)
        return {"edition_id": audit.edition_id, "published": 0, "reason": "commission_failed"}

    out = commission_handoff.envelope.output or {}
    selected = out.get("selected") or out.get("commissioned") or []
    audit.emit("commission_complete", selected=len(selected), editor_held=len(out.get("held") or []),
               prefilter_held=len(pre_held))

    story_ids: list[str] = []
    existing_ids = set(store.list_ids())
    for sel in selected:
        b, packet_resolved = _resolve_packet(sel, filtered_pitches)
        if packet_resolved is None:
            audit.reject("editor", None, f"could not resolve packet for {sel!r}")
            continue
        section = _normalise_section(sel.get("section") or b, beats_cfg)
        section_prefix = _beat_config(beats_cfg, b).get("section_prefix", b[:4] or "url")
        slug_hint = sel.get("slug_hint") or packet_resolved.get("working_headline") or "untitled"
        story_id = _make_story_id(section_prefix, slug_hint, existing_ids)
        existing_ids.add(story_id)
        try:
            story = Story(
                story_id=story_id,
                section=section,
                slug=slugify(slug_hint)[:60] or story_id,
                format=_coerce_format(sel.get("format")),
                priority=_coerce_priority(sel.get("priority")),
                research_packet=packet_resolved,
                editor_assignment=sel.get("editor_assignment"),
            )
            store.create(story)
            store.transition(story_id, StoryStatus.SELECTED, AgentRole.EDITOR)
            store.transition(story_id, StoryStatus.ASSIGNED, AgentRole.EDITOR)
            story_ids.append(story_id)
            audit.emit("story_commissioned", story_id=story_id, section=section, format=story.format.value)
        except (ValidationError, StateError) as e:
            audit.error("commission", str(e))
            continue

    published_count = 0
    for story_id in story_ids:
        try:
            if await _run_story_pipeline(story_id, store, audit, dry_run):
                published_count += 1
        except Exception as e:
            audit.error(f"pipeline:{story_id}", str(e))

    audit.emit("edition_end", published=published_count, commissioned=len(story_ids))
    return {
        "edition_id": audit.edition_id,
        "commissioned": len(story_ids),
        "published": published_count,
        "story_ids": story_ids,
    }


async def run_loop(
    beats: list[str] | None = None,
    time_window: str = "24h",
    dry_run: bool = False,
    max_per_beat: int = 1,
    sleep_between_beats: float = 1.0,
) -> None:
    """Run one beat at a time, looping back to the first after the last completes.
    Designed to be killed by a SIGTERM from the supervisor (UI server).
    """
    load_dotenv()
    beats_cfg = _load_yaml(CONFIG_DIR / "beats.yaml")
    if not beats:
        beats = (beats_cfg.get("edition", {}) or {}).get("default_beats") \
                or [b["id"] for b in beats_cfg.get("beats", [])]
    if not beats:
        print("loop: no beats configured", flush=True)
        return

    cycle = 0
    while True:
        cycle += 1
        print(f"=== cycle {cycle} ===", flush=True)
        for beat in beats:
            print(f"--- cycle {cycle} | beat {beat} ---", flush=True)
            try:
                await run_edition(
                    beats=[beat],
                    time_window=time_window,
                    dry_run=dry_run,
                    max_per_beat=max_per_beat,
                    max_stories=max_per_beat,
                )
            except Exception as e:
                print(f"loop: beat {beat} failed: {e}", flush=True)
            if sleep_between_beats > 0:
                await asyncio.sleep(sleep_between_beats)


MAX_QA_RETRIES = 3  # subedit→qa cycles before we give up (3 retries = up to 4 attempts)


async def _step_writer(story_id: str, store: StoryStore, audit: AuditLog) -> bool:
    story = store.load(story_id)
    _bcast(audit, "writer", story_id)
    audit.agent_call_start("writer", story_id, "draft")
    try:
        h = await writer.draft(story.model_dump(mode="json"))
        store.attach(story_id, "draft", h.envelope.output, AgentRole.WRITER)
        store.transition(story_id, StoryStatus.DRAFTED, AgentRole.WRITER)
        audit.agent_call_end("writer", story_id, True)
        return True
    except Exception as e:
        audit.agent_call_end("writer", story_id, False, str(e))
        return False


async def _step_subeditor(story_id: str, store: StoryStore, audit: AuditLog,
                          required_fixes: list[str] | None = None) -> bool:
    story = store.load(story_id)
    # Unresolved fact queries are now a flag, not a block — they surface as an
    # "Editor's note" on the published page and are logged for the live UI.
    draft = story.draft
    if draft and draft.fact_queries:
        audit.emit("fact_queries_flagged", story_id=story_id, queries=draft.fact_queries)
    _bcast(audit, "subeditor", story_id)
    audit.agent_call_start("subeditor", story_id, "edit")
    try:
        h = await subeditor.edit(story.model_dump(mode="json"), required_fixes=required_fixes)
        store.attach(story_id, "subedit", h.envelope.output, AgentRole.SUBEDITOR)
        store.transition(story_id, StoryStatus.SUBEDITED, AgentRole.SUBEDITOR)
        audit.agent_call_end("subeditor", story_id, True)
        return True
    except Exception as e:
        audit.agent_call_end("subeditor", story_id, False, str(e))
        return False


async def _step_picture_editor(story_id: str, store: StoryStore, audit: AuditLog) -> bool:
    story = store.load(story_id)
    query = _image_query_from(story)
    candidates = await unsplash.search(query) if os.environ.get("UNSPLASH_ACCESS_KEY") else []
    audit.emit("image_candidates", story_id=story_id, query=query, count=len(candidates))
    _bcast(audit, "picture_editor", story_id)
    audit.agent_call_start("picture_editor", story_id, f"q={query}")
    try:
        h = await picture_editor.select(story.model_dump(mode="json"), candidates)
        store.attach(story_id, "visuals", h.envelope.output, AgentRole.PICTURE_EDITOR)
        store.transition(story_id, StoryStatus.VISUALS_READY, AgentRole.PICTURE_EDITOR)
        audit.agent_call_end("picture_editor", story_id, True)
        return True
    except Exception as e:
        audit.agent_call_end("picture_editor", story_id, False, str(e))
        # Graceful degrade to placeholder
        try:
            store.attach(story_id, "visuals", {
                "selected_asset": {"type": "placeholder", "url": None, "rights_status": "placeholder"},
                "caption": "", "alt_text": "", "crop_guidance": "",
            }, AgentRole.PICTURE_EDITOR)
            store.transition(story_id, StoryStatus.VISUALS_READY, AgentRole.PICTURE_EDITOR)
            return True
        except StateError:
            return False


async def _step_layout(story_id: str, store: StoryStore, audit: AuditLog) -> bool:
    story = store.load(story_id)
    slots_used = _slot_counts(store)
    _bcast(audit, "layout_designer", story_id)
    audit.agent_call_start("layout_designer", story_id, "design")
    try:
        h = await layout_designer.design(story.model_dump(mode="json"), slots_used)
        store.attach(story_id, "layout", h.envelope.output, AgentRole.LAYOUT_DESIGNER)
        store.transition(story_id, StoryStatus.LAYOUT_READY, AgentRole.LAYOUT_DESIGNER)
        audit.agent_call_end("layout_designer", story_id, True)
        return True
    except Exception as e:
        audit.agent_call_end("layout_designer", story_id, False, str(e))
        return False


async def _step_qa(story_id: str, store: StoryStore, audit: AuditLog) -> tuple[bool, dict | None]:
    """Returns (ok_to_continue, qa_output). If BLOCK, ok is False and qa_output has the fixes."""
    story = store.load(story_id)
    _bcast(audit, "qa", story_id)
    audit.agent_call_start("qa", story_id, "review")
    try:
        h = await qa.review(story.model_dump(mode="json"))
    except Exception as e:
        audit.agent_call_end("qa", story_id, False, str(e))
        return False, None
    qa_out = h.envelope.output
    store.attach(story_id, "qa", qa_out, AgentRole.QA)
    audit.agent_call_end("qa", story_id, True, f"verdict={qa_out.get('verdict')}")
    if qa_out.get("verdict") == "BLOCK":
        store.block(story_id, str(qa_out.get("issues", [])))
        audit.emit("story_blocked", story_id=story_id)
        return False, qa_out
    try:
        store.transition(story_id, StoryStatus.QA_PASSED, AgentRole.QA)
    except StateError as e:
        audit.error(f"qa_transition:{story_id}", str(e))
        return False, qa_out
    return True, qa_out


async def _step_approve(story_id: str, store: StoryStore, audit: AuditLog, qa_out: dict) -> dict | None:
    story = store.load(story_id)
    _bcast(audit, "editor", story_id)
    audit.agent_call_start("editor", story_id, "approve")
    try:
        h = await editor.approve(story.model_dump(mode="json"), qa_out)
        audit.agent_call_end("editor", story_id, True)
    except Exception as e:
        audit.agent_call_end("editor", story_id, False, str(e))
        return None
    approval = h.envelope.output or {}
    decision = str(approval.get("decision") or "").strip().lower()
    if decision not in {"approve", "approved", "ok", "ship", "publish"}:
        audit.emit("story_sent_back", story_id=story_id, notes=approval.get("notes") or approval.get("rationale"))
        return None
    try:
        store.transition(story_id, StoryStatus.APPROVED, AgentRole.EDITOR)
    except StateError as e:
        audit.error(f"approval_transition:{story_id}", str(e))
        return None
    return approval


async def _step_publish(story_id: str, store: StoryStore, audit: AuditLog,
                        approval: dict, dry_run: bool) -> bool:
    story = store.load(story_id)
    _bcast(audit, "publisher", story_id)
    audit.agent_call_start("publisher", story_id, "directive")
    try:
        h = await publisher.directive(story.model_dump(mode="json"), approval)
        audit.agent_call_end("publisher", story_id, True)
    except Exception as e:
        audit.agent_call_end("publisher", story_id, False, str(e))
        return False
    if h.envelope.status != HandoffStatus.READY:
        audit.emit("publisher_blocked", story_id=story_id, risks=h.envelope.risks)
        return False

    pub_out = h.envelope.output or {}
    if approval.get("chosen_headline"):
        pub_out["chosen_headline"] = approval["chosen_headline"]
    if approval.get("chosen_subhead"):
        pub_out["chosen_subhead"] = approval["chosen_subhead"]
    pub_out.setdefault("published_at", _now_iso())

    visuals = story.visuals
    if visuals and visuals.selected_asset and visuals.selected_asset.url and visuals.selected_asset.type != "placeholder":
        try:
            dest = cms.images_dir() / f"{story.slug}.jpg"
            await unsplash.download(visuals.selected_asset.url, dest)
            pub_out["hero_image_local"] = cms.image_public_url(f"{story.slug}.jpg")
        except Exception as e:
            audit.error(f"image_download:{story_id}", str(e))

    if dry_run:
        audit.emit("dry_run_skip_publish", story_id=story_id)
        return True

    try:
        path = cms.write_article(story.model_dump(mode="json"), pub_out)
    except Exception as e:
        audit.error(f"cms_write:{story_id}", str(e))
        return False

    url = cms.url_for(story.section, story.slug)
    slot_raw = pub_out.get("homepage_slot") or (story.layout.homepage_slot.value if story.layout else "none")
    try:
        slot_enum = HomepageSlot(slot_raw)
    except ValueError:
        slot_enum = HomepageSlot.NONE

    publication = Publication(
        published=True,
        published_at=pub_out["published_at"],
        url=url,
        homepage_slot=slot_enum,
        cms_entry_id=story.slug,
    )
    store.attach(story_id, "publication", publication.model_dump(mode="json"), AgentRole.PUBLISHER)
    store.transition(story_id, StoryStatus.PUBLISHED, AgentRole.PUBLISHER)
    audit.publish(story_id, url, slot_enum.value)
    audit.emit("story_published", story_id=story_id, path=str(path), url=url)
    return True


async def _run_story_pipeline(story_id: str, store: StoryStore, audit: AuditLog, dry_run: bool) -> bool:
    """Drive a story through its remaining states. Works for fresh or resumed stories."""
    qa_retries = 0
    qa_out: dict | None = None
    approval: dict | None = None

    # Safety: cap total iterations to prevent infinite loops on a pathological state.
    max_iterations = 12
    for _ in range(max_iterations):
        story = store.load(story_id)
        state = story.status

        if state in (StoryStatus.PITCHED, StoryStatus.SELECTED, StoryStatus.ASSIGNED):
            if not await _step_writer(story_id, store, audit):
                return False
        elif state == StoryStatus.RESEARCH_READY:
            # Research packet is ready but writer hasn't run yet
            if not await _step_writer(story_id, store, audit):
                return False
        elif state == StoryStatus.DRAFTED:
            if not await _step_subeditor(story_id, store, audit):
                return False
        elif state == StoryStatus.SUBEDITED:
            # If visuals already attached (retry path), skip picture editor call
            if story.visuals and story.visuals.selected_asset:
                try:
                    store.transition(story_id, StoryStatus.VISUALS_READY, AgentRole.PICTURE_EDITOR)
                    audit.emit("picture_editor_skipped", story_id=story_id, reason="visuals_already_set")
                except StateError as e:
                    audit.error(f"visuals_transition:{story_id}", str(e))
                    return False
            else:
                if not await _step_picture_editor(story_id, store, audit):
                    return False
        elif state == StoryStatus.VISUALS_READY:
            if not await _step_layout(story_id, store, audit):
                return False
        elif state == StoryStatus.LAYOUT_READY:
            ok, qa_out = await _step_qa(story_id, store, audit)
            if not ok:
                # If blocked, decide whether to retry via subeditor
                if qa_out and qa_out.get("verdict") == "BLOCK" and qa_retries < MAX_QA_RETRIES:
                    qa_retries += 1
                    audit.emit("qa_retry", story_id=story_id, attempt=qa_retries)
                    fixes = qa_out.get("required_fixes") or [i.get("message", "") for i in (qa_out.get("issues") or [])]
                    # Re-enter via subeditor (state machine allows qa_blocked → subedited for this role)
                    if not await _step_subeditor(story_id, store, audit, required_fixes=fixes):
                        return False
                    # Layout stays valid; we transition subedited → layout_ready via LayoutDesigner's rule
                    # But we already have a layout; just route back to layout step so slots re-count stays honest
                    if not await _step_layout(story_id, store, audit):
                        return False
                    continue  # next iteration lands on LAYOUT_READY → QA again
                return False
        elif state == StoryStatus.QA_BLOCKED:
            # Resumed story in blocked state — try once
            if qa_retries >= MAX_QA_RETRIES:
                audit.emit("qa_retry_exhausted", story_id=story_id)
                return False
            qa_retries += 1
            if not await _step_subeditor(story_id, store, audit,
                                         required_fixes=(store.load(story_id).qa.required_fixes if store.load(story_id).qa else [])):
                return False
        elif state == StoryStatus.QA_PASSED:
            if qa_out is None:
                qa_out = store.load(story_id).qa.model_dump(mode="json") if store.load(story_id).qa else {}
            approval = await _step_approve(story_id, store, audit, qa_out)
            if approval is None:
                return False
        elif state == StoryStatus.APPROVED:
            if approval is None:
                # Resumed run — reconstruct a minimal approval dict
                approval = {"decision": "approve"}
            return await _step_publish(story_id, store, audit, approval, dry_run)
        elif state == StoryStatus.PUBLISHED:
            audit.emit("already_published", story_id=story_id)
            return True
        elif state in (StoryStatus.ARCHIVED, StoryStatus.UPDATED):
            return False
        else:
            audit.error(f"unknown_state:{story_id}", state.value)
            return False

    audit.emit("pipeline_iteration_cap", story_id=story_id)
    return False


# ---------- resume + summary ----------

async def resume_story(story_id: str, dry_run: bool = False) -> dict[str, Any]:
    """Pick up an existing story wherever it left off and drive it forward."""
    load_dotenv()
    store = StoryStore(os.environ.get("NEWSROOM_STORIES_DIR", ROOT / "stories"))
    audit = AuditLog(os.environ.get("NEWSROOM_LOGS_DIR", ROOT / "logs"))
    if not store.exists(story_id):
        audit.error("resume", f"no such story: {story_id}")
        return {"edition_id": audit.edition_id, "published": 0, "reason": f"no_story:{story_id}"}
    audit.emit("resume_story", story_id=story_id, from_state=store.load(story_id).status.value, dry_run=dry_run)
    ok = False
    try:
        ok = await _run_story_pipeline(story_id, store, audit, dry_run)
    except Exception as e:
        audit.error(f"resume:{story_id}", str(e))
    audit.emit("edition_end", published=1 if ok else 0, resumed=story_id)
    return {
        "edition_id": audit.edition_id,
        "commissioned": 1,
        "published": 1 if ok else 0,
        "story_ids": [story_id],
        "resumed": True,
    }


def print_summary(result: dict[str, Any]) -> None:
    """End-of-run table: published / held / blocked."""
    stories_dir = Path(os.environ.get("NEWSROOM_STORIES_DIR", ROOT / "stories"))
    edition_id = result.get("edition_id", "?")
    commissioned = result.get("commissioned", 0)
    published = result.get("published", 0)
    held = result.get("held", 0)
    reason = result.get("reason")

    print()
    print("=" * 72)
    print(f"Edition: {edition_id}")
    print(f"Commissioned: {commissioned}  |  Published: {published}  |  Held: {held}")
    if reason:
        print(f"Reason: {reason}")
    print("-" * 72)

    story_ids = result.get("story_ids") or []
    if not story_ids:
        print("(no stories)")
        print("=" * 72)
        return

    store = StoryStore(stories_dir)
    rows = []
    for sid in story_ids:
        try:
            s = store.load(sid)
        except StateError:
            continue
        subedit = s.subedit
        headline = ""
        if subedit and subedit.headline_options:
            headline = subedit.headline_options[0]
        elif s.draft:
            headline = s.draft.headline_suggestion
        elif s.research_packet:
            headline = s.research_packet.working_headline
        rows.append((s.status.value, s.section, (headline or "")[:58], sid))

    # Sort: published first, then blocked, then others
    order = {"published": 0, "approved": 1, "qa_passed": 2, "qa_blocked": 3}
    rows.sort(key=lambda r: (order.get(r[0], 99), r[1]))

    print(f"{'STATUS':16}  {'SECTION':12}  {'HEADLINE':58}")
    print("-" * 72)
    for status, section, headline, sid in rows:
        print(f"{status:16}  {section:12}  {headline:58}")
    print("=" * 72)


# ---------- CLI ----------

def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="newsroom", description="Run a daily edition.")
    p.add_argument("--beats", default=None, help="Comma-separated beat ids; default from beats.yaml")
    p.add_argument("--time-window", default="24h", help="How recent stories must be (e.g. 24h, 72h).")
    p.add_argument("--dry-run", action="store_true", help="Run all stages but don't write to site/.")
    p.add_argument("--max-stories", type=int, default=None,
                   help="Cap total stories commissioned this edition.")
    p.add_argument("--max-per-beat", type=int, default=None,
                   help="Cap pitches kept per beat before commissioning.")
    p.add_argument("--story-id", default=None,
                   help="Resume the pipeline for a specific story_id (skips research & commissioning).")
    p.add_argument("--url", default=None,
                   help="Skip research entirely; commission a single story from the given URL.")
    p.add_argument("--loop", action="store_true",
                   help="Run one beat at a time forever, looping back after the last beat.")
    return p.parse_args()


def cli() -> None:
    args = _parse_args()
    beats = [b.strip() for b in args.beats.split(",")] if args.beats else None
    if args.url:
        result = asyncio.run(run_from_url(args.url, dry_run=args.dry_run))
    elif args.loop:
        try:
            asyncio.run(run_loop(
                beats=beats,
                time_window=args.time_window,
                dry_run=args.dry_run,
                max_per_beat=args.max_per_beat or 1,
            ))
        except KeyboardInterrupt:
            print("\nloop stopped", flush=True)
        return
    elif args.story_id:
        result = asyncio.run(resume_story(args.story_id, dry_run=args.dry_run))
    else:
        result = asyncio.run(run_edition(
            beats=beats,
            time_window=args.time_window,
            dry_run=args.dry_run,
            max_stories=args.max_stories,
            max_per_beat=args.max_per_beat,
        ))
    print_summary(result)


if __name__ == "__main__":
    cli()
