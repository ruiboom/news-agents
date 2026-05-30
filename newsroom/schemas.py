"""Pydantic schemas for every stage output and the §14 handoff wrapper.

Mirrors spec sections 9.1–9.8 and 14. Validation here is the only thing
between unstructured agent output and the StoryStore state machine.
"""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ------------- Enums -------------

class StoryStatus(str, Enum):
    PITCHED = "pitched"
    SELECTED = "selected"
    ASSIGNED = "assigned"
    RESEARCH_READY = "research_ready"
    DRAFTED = "drafted"
    SUBEDITED = "subedited"
    VISUALS_READY = "visuals_ready"
    LAYOUT_READY = "layout_ready"
    QA_PASSED = "qa_passed"
    QA_BLOCKED = "qa_blocked"
    APPROVED = "approved"
    PUBLISHED = "published"
    UPDATED = "updated"
    ARCHIVED = "archived"


class StoryFormat(str, Enum):
    STANDARD_NEWS = "standard_news"
    NEWS_BRIEF = "news_brief"
    EXPLAINER = "explainer"
    ROUNDUP = "roundup"
    LIVE_UPDATE = "live_update"


class Freshness(str, Enum):
    WITHIN_1H = "within_1h"
    WITHIN_12H = "within_12h"
    WITHIN_24H = "within_24h"
    WITHIN_72H = "within_72h"
    OLDER = "older"


class Priority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class HomepageSlot(str, Enum):
    HERO_PRIMARY = "hero_primary"
    HERO_SECONDARY = "hero_secondary"
    LEAD_SECTION = "lead_section"
    STANDARD_CARD = "standard_card"
    TICKER = "ticker"
    NONE = "none"


class ArticleTemplate(str, Enum):
    STANDARD = "standard"
    STANDARD_WITH_SIDEBAR = "standard_with_sidebar"
    LONGFORM = "longform"
    BRIEF_CARD = "brief_card"
    LIVE = "live"


class QAVerdict(str, Enum):
    PASS = "PASS"
    PASS_WITH_MINOR_FIXES = "PASS_WITH_MINOR_FIXES"
    BLOCK = "BLOCK"


class HandoffStatus(str, Enum):
    READY = "ready"
    NEEDS_REVIEW = "needs_review"
    BLOCKED = "blocked"


class AgentRole(str, Enum):
    EDITOR = "editor"
    RESEARCH = "research"
    WRITER = "writer"
    SUBEDITOR = "subeditor"
    PICTURE_EDITOR = "picture_editor"
    LAYOUT_DESIGNER = "layout_designer"
    QA = "qa"
    PUBLISHER = "publisher"


# ------------- Sub-objects -------------

class Source(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    url: str
    type: Literal["primary", "secondary", "social"] = "secondary"
    reliability: Literal["high", "medium", "low"] = "medium"
    published_at: str | None = None


class ResearchPacket(BaseModel):
    model_config = ConfigDict(extra="ignore")
    working_headline: str
    summary: str
    why_it_matters: str
    key_facts: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    sources: list[Source]
    freshness: Freshness
    confidence: float = Field(ge=0.0, le=1.0)
    recommendation: Literal["pitch", "hold", "drop"]

    @field_validator("sources")
    @classmethod
    def _at_least_one_source(cls, v: list[Source]) -> list[Source]:
        if not v:
            raise ValueError("research packet must have at least one source")
        return v


class EditorialBrief(BaseModel):
    model_config = ConfigDict(extra="ignore")
    angle: str
    target_length: int
    tone_notes: str = ""
    deadline: str
    format: StoryFormat = StoryFormat.STANDARD_NEWS


class Draft(BaseModel):
    model_config = ConfigDict(extra="ignore")
    headline_suggestion: str
    standfirst: str
    body: str
    fact_queries: list[str] = Field(default_factory=list)


class Subedit(BaseModel):
    model_config = ConfigDict(extra="ignore")
    edited_body: str
    headline_options: list[str] = Field(min_length=1)
    subhead_options: list[str] = Field(default_factory=list)
    homepage_teaser: str
    style_flags: list[str] = Field(default_factory=list)


class Asset(BaseModel):
    model_config = ConfigDict(extra="ignore")
    type: Literal["photo", "illustration", "placeholder"] = "photo"
    url: str | None = None
    rights_status: Literal["licensed", "public_domain", "placeholder"] = "licensed"
    credit: str | None = None


class Visuals(BaseModel):
    model_config = ConfigDict(extra="ignore")
    selected_asset: Asset
    caption: str
    alt_text: str
    crop_guidance: str = "16:9"
    fallback_asset: Asset | None = None


class Layout(BaseModel):
    model_config = ConfigDict(extra="ignore")
    homepage_slot: HomepageSlot
    article_template: ArticleTemplate
    components: list[str] = Field(default_factory=list)
    responsive_notes: str = ""
    packaging_adjustments: list[str] = Field(default_factory=list)


class QAIssue(BaseModel):
    model_config = ConfigDict(extra="ignore")
    severity: Literal["low", "medium", "high"]
    message: str


class QAResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verdict: QAVerdict
    issues: list[QAIssue] = Field(default_factory=list)
    required_fixes: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class Publication(BaseModel):
    model_config = ConfigDict(extra="ignore")
    published: bool
    published_at: str
    url: str
    homepage_slot: HomepageSlot = HomepageSlot.NONE
    cms_entry_id: str | None = None
    post_publish_issues: list[str] = Field(default_factory=list)


# ------------- Story object (§9.1) -------------

class Story(BaseModel):
    model_config = ConfigDict(extra="allow")

    story_id: str
    section: str
    status: StoryStatus = StoryStatus.PITCHED
    priority: Priority = Priority.MEDIUM
    slug: str
    format: StoryFormat = StoryFormat.STANDARD_NEWS

    editor_assignment: EditorialBrief | None = None
    research_packet: ResearchPacket | None = None
    draft: Draft | None = None
    subedit: Subedit | None = None
    visuals: Visuals | None = None
    layout: Layout | None = None
    qa: QAResult | None = None
    publication: Publication | None = None

    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    history: list[dict[str, Any]] = Field(default_factory=list)


# ------------- §14 Handoff Envelope -------------

class HandoffEnvelope(BaseModel):
    model_config = ConfigDict(extra="ignore")

    status: HandoffStatus
    agent: AgentRole
    story_id: str | None = None
    next_recommended_agent: AgentRole | str | None = None
    output: dict[str, Any] = Field(default_factory=dict)
    risks: list[str] = Field(default_factory=list)
    notes_for_next_agent: str = ""
