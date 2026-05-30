"""CMS writer: persists finalized stories into the Astro content collection.

Writes Markdown + YAML frontmatter under site/src/content/articles/{slug}.md.
Idempotent by slug — re-running Publisher on the same story_id updates in place.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


def site_dir() -> Path:
    return Path(os.environ.get("NEWSROOM_SITE_DIR", "./site")).resolve()


def articles_dir() -> Path:
    return site_dir() / "src" / "content" / "articles"


def images_dir() -> Path:
    return site_dir() / "public" / "images"


def article_path(slug: str) -> Path:
    return articles_dir() / f"{slug}.md"


def image_public_url(filename: str) -> str:
    return f"/images/{filename}"


def _frontmatter_dict(story: dict[str, Any], directive: dict[str, Any]) -> dict[str, Any]:
    subedit = story.get("subedit") or {}
    packet = story.get("research_packet") or {}
    visuals = story.get("visuals") or {}
    layout = story.get("layout") or {}
    publication = directive  # comes from Publisher agent output

    chosen_headline = publication.get("chosen_headline") or (subedit.get("headline_options") or [None])[0]
    if not chosen_headline:
        chosen_headline = story.get("slug") or story.get("story_id")
    chosen_standfirst = publication.get("chosen_standfirst") or (story.get("draft") or {}).get("standfirst") or ""

    hero = None
    asset = visuals.get("selected_asset") if visuals else None
    if asset and asset.get("url"):
        hero = {
            "src": publication.get("hero_image_local") or asset["url"],
            "alt": visuals.get("alt_text", ""),
            "caption": visuals.get("caption", ""),
            "credit": asset.get("credit"),
            "rights": asset.get("rights_status", "licensed"),
        }

    fm = {
        "story_id": story["story_id"],
        "headline": chosen_headline,
        "standfirst": chosen_standfirst,
        "section": story["section"],
        "published_at": publication.get("published_at") or datetime.now(timezone.utc).isoformat(),
        "format": story.get("format", "standard_news"),
        "template": (layout.get("article_template") or "standard"),
        "homepage_slot": publication.get("homepage_slot") or layout.get("homepage_slot", "none"),
        "components": layout.get("components") or ["standfirst", "body"],
        "sources": [
            {"title": s.get("title"), "url": s.get("url"), "type": s.get("type", "secondary"),
             "reliability": s.get("reliability", "medium")}
            for s in (packet.get("sources") or [])
            if s.get("url")
        ],
        "teaser": subedit.get("homepage_teaser"),
    }
    if hero:
        fm["hero_image"] = hero
    if publication.get("updated_at"):
        fm["updated_at"] = publication["updated_at"]

    # Unverified claims (from writer's fact_queries) surface as an Editor's Note on the page
    draft = story.get("draft") or {}
    unverified = [q for q in (draft.get("fact_queries") or []) if q]
    if unverified:
        fm["unverified"] = unverified

    # QA flagged issues — surface as transparency notes alongside the article
    qa = story.get("qa") or {}
    qa_issues = [
        {"severity": i.get("severity", "low"), "message": i.get("message", "")}
        for i in (qa.get("issues") or [])
        if i.get("message")
    ]
    if qa_issues:
        fm["qa_notes"] = qa_issues
    return fm


def write_article(story: dict[str, Any], directive: dict[str, Any]) -> Path:
    """Persist the article; idempotent by slug."""
    articles_dir().mkdir(parents=True, exist_ok=True)
    fm = _frontmatter_dict(story, directive)
    body = (story.get("subedit") or {}).get("edited_body") or (story.get("draft") or {}).get("body") or ""
    content = "---\n" + yaml.safe_dump(fm, sort_keys=False, allow_unicode=True) + "---\n\n" + body.strip() + "\n"
    path = article_path(story["slug"])
    path.write_text(content, encoding="utf-8")
    return path


def url_for(section: str, slug: str) -> str:
    base = os.environ.get("NEWSROOM_SITE_URL", "http://localhost:4321").rstrip("/")
    return f"{base}/{section}/{slug}"


def list_published() -> list[dict[str, Any]]:
    out = []
    if not articles_dir().exists():
        return out
    for p in articles_dir().glob("*.md"):
        text = p.read_text()
        if text.startswith("---"):
            _, fm_text, _ = text.split("---", 2)
            try:
                fm = yaml.safe_load(fm_text) or {}
                fm["_path"] = str(p)
                out.append(fm)
            except yaml.YAMLError:
                continue
    return out
