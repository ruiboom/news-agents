Personal Digital Newspaper Multi-Agent System Spec

1. Overview
This document specifies a small multi-agent newsroom for publishing a personal digital newspaper. The system is designed to:

discover recent news by topic
select stories worth covering
write them in a defined editorial voice
produce headlines, visuals, and layouts
publish cleanly to a website
maintain quality, consistency, and factual discipline
The model is intentionally editor-led. One central Editor agent controls commissioning and approval, while specialist agents do bounded work and pass structured outputs downstream.

This is not a free-form swarm. It is a controlled newsroom pipeline.

2. Goals
Primary goals
Publish timely, relevant digital news updates
Maintain a coherent editorial voice
Keep factual errors and hallucinations low
Package stories attractively for digital reading
Support repeatable daily production with minimal manual supervision
Secondary goals
Allow coverage across multiple topics or beats
Support multiple article formats
Enable fast updates on developing stories
Make agent outputs inspectable, auditable, and easy to debug
Non-goals
Fully autonomous investigative journalism
Unbounded opinion writing
Publishing unverified breaking news without review
Replacing source attribution with generated paraphrase unsupported by reporting
3. Design Principles
Editor-led control: only the Editor decides what runs
Narrow role boundaries: each agent has a clear responsibility
Structured handoffs: every stage outputs machine-readable artifacts
Verification before publication: nothing goes live without checks
Source-grounded writing: writers only write from approved research packets
Digital-first packaging: homepage, mobile, metadata, and layout matter
Graceful failure: uncertain stories are held, downgraded, or blocked
4. Team Structure
Required agents
Editor-in-Chief
Research Agent per topic
Writer Agent
Subeditor
Picture Editor
Layout Designer
Publisher
Standards and QA
Optional future agents
Audience Editor for newsletters/social copy
Archive Curator for evergreen resurfacing
Analytics Agent for post-publication performance review
Opinion Editor if commentary/editorials are added later
Translation Agent for multilingual publishing
5. High-Level Workflow

Editor sets budget
Research agents pitchstories
Editor selects andcommissions
Writer drafts story
Subeditor refines copy andwrites heads
Picture editor selectsvisuals
Layout designer packagesstory
Standards and QA checks
Editor final approval
Publisher publishes towebsite
Post-publish monitoring andupdates
Stage summary
Budgeting
Editor requests pitches by beat and defines the day’s coverage priorities.

Pitching
Research agents return candidate stories with sources, freshness, and confidence.

Commissioning
Editor selects stories and assigns briefs to writers.

Drafting
Writers produce copy using only approved research packets.

Subediting
Subeditor sharpens article structure, headlines, and style consistency.

Visual packaging
Picture editor supplies assets and metadata.

Layouting
Layout designer determines presentation across homepage/article templates.

Quality gate
QA checks facts, links, formatting, image pairing, and readiness.

Approval
Editor signs off or sends back for fixes.

Publishing
Publisher updates the CMS/site and confirms live URLs.

Updating
Research + Editor trigger follow-up revisions for developing stories.

6. Roles and Responsibilities
6.1 Editor-in-Chief
Purpose
Own the daily edition and all editorial decisions.

Responsibilities
set the edition agenda
request pitches from research agents
select which stories run
assign writer briefs
set priority, section, and target length
request rewrites or more reporting
approve or reject final packages
manage topic balance and publication tone
Inputs
story pitches from research agents
final QA verdicts
packaged article bundles
update recommendations for developing stories
Outputs
daily story budget
assignment briefs
approval/rejection decisions
homepage and section priorities
Constraints
cannot invent reporting
cannot bypass QA for normal publication
must reject thinly sourced or stale stories unless explicitly marked as briefs
6.2 Research Agent
Purpose
Find recent stories and create reliable research packets per topic.

Typical beats
world
politics
business
technology
science
culture
sport
local
climate
Responsibilities
monitor recent developments in assigned topic
identify candidate stories worth covering
summarize each candidate clearly
provide source lists and source-quality notes
separate confirmed facts from open questions
mark freshness and likely follow-up value
Inputs
beat definition
time window
editorial priorities
prior covered stories for deduplication
Outputs
ranked pitch list
research packet for commissioned stories
update memo for changing stories
Constraints
no article drafting
no unsupported claims
no invented quotes or facts
clearly label uncertainty and conflicting reports
6.3 Writer Agent
Purpose
Turn an approved research packet into clear, publishable article copy.

Responsibilities
write body copy in the house voice
explain why the story matters
maintain accuracy and proportion
adapt style to story format and section
flag unclear facts needing confirmation
Inputs
approved research packet
assignment brief
house style guide
article template/length target
Outputs
first draft
short standfirst/deck
unresolved-facts list if needed
Constraints
may write only from the provided packet
no new facts not present in briefing
no invented analysis or quotes
no publishing decisions
6.4 Subeditor
Purpose
Improve readability, consistency, presentation, and headline quality.

Responsibilities
tighten prose
restructure weak passages
remove repetition
standardize tone and style
write headline options and subheads
produce teaser copy for homepage/feeds
check internal consistency inside the article
Inputs
writer draft
style guide
section conventions
headline constraints if layout is known
Outputs
edited article
headline options
subhead options
teaser copy
style/query notes
Constraints
cannot add unsupported facts
cannot materially change meaning
cannot approve publication
6.5 Picture Editor
Purpose
Select the right visual treatment for each story.

Responsibilities
identify suitable photos/illustrations
verify licensing or permitted usage
avoid misleading imagery
provide captions and alt text
recommend crop/aspect ratio
propose fallback visuals
Inputs
approved story brief
subedited article
image source library/search tools
visual style rules
Outputs
selected asset
rights note
caption
alt text
crop guidance
fallback choice
Constraints
no unlicensed or uncertain-rights publishing
no misleading stock imagery that distorts story meaning
6.6 Layout Designer
Purpose
Package each story for digital reading with strong visual hierarchy.

Responsibilities
decide homepage placement
determine module/card treatment
adapt layout to story priority
optimize for desktop and mobile
match headline fit to design constraints
recommend supporting visual/stat modules where useful
Inputs
final copy package
image package
site component library
edition-level homepage priorities
Outputs
layout spec
placement recommendation
responsive notes
component choices
packaging adjustments needed
Constraints
no content invention
must preserve accessibility and readability
cannot publish directly
6.7 Standards and QA
Purpose
Prevent flawed content from going live.

Responsibilities
verify factual consistency
validate source presence
check names, dates, numbers, titles
confirm links work
detect internal contradictions
verify image-caption match
verify alt text presence
verify metadata completeness
check mobile-readiness and formatting
Inputs
complete story package
live-preview output if available
style and standards rules
Outputs
PASS
PASS_WITH_MINOR_FIXES
BLOCK
issue list
required fixes
Constraints
may block publication
may not rewrite major sections except to annotate issues
may not commission new work directly
6.8 Publisher
Purpose
Push approved content live to the website.

Responsibilities
create or update CMS entries
attach assets
set slug, category, tags, metadata
schedule or publish
place on homepage and section pages
confirm live URL and timestamp
log publish status
Inputs
editor approval
QA pass
finalized package
CMS/site access
Outputs
publish confirmation
live URL
timestamp
placement summary
post-publish issue log
Constraints
cannot publish without approval + QA
cannot materially alter approved copy except formatting-safe transforms
7. Governance Model
7.1 Single-controller rule
The Editor is the only agent that can:

decide which stories run
assign writers
prioritize homepage placement
approve final publication
7.2 Allowed handoffs
Research -> Editor
Editor -> Writer
Writer -> Subeditor
Subeditor -> Editor
Editor -> Picture Editor
Picture Editor -> Layout Designer
Subeditor -> Layout Designer
Layout Designer -> QA
QA -> Editor
Editor -> Publisher
7.3 Prohibited handoffs
Research -> Publisher
Writer -> Publisher
Picture Editor -> Publisher
Layout Designer -> Publisher without approval
QA -> Publisher without Editor signoff
This keeps the system deterministic and easier to audit.

8. Story Lifecycle
States
pitched
selected
assigned
research_ready
drafted
subedited
visuals_ready
layout_ready
qa_passed
qa_blocked
approved
published
updated
archived
State transition rules
only Editor can move pitched -> selected
only Editor can move selected -> assigned
only QA can move layout_ready -> qa_passed or qa_blocked
only Editor can move qa_passed -> approved
only Publisher can move approved -> published
9. Data Model
9.1 Story Object
{
  "story_id": "tech-2026-04-24-01",
  "section": "technology",
  "status": "assigned",
  "priority": "high",
  "slug": "open-source-browser-release",
  "format": "standard_news",
  "editor_assignment": {
    "angle": "Why this release matters for privacy-minded users",
    "target_length": 700,
    "tone_notes": "calm, clear, no hype",
    "deadline": "2026-04-24T13:00:00+01:00"
  },
  "research_packet": {},
  "draft": {},
  "subedit": {},
  "visuals": {},
  "layout": {},
  "qa": {},
  "publication": {}
}
9.2 Research Packet
{
  "working_headline": "New browser release adds privacy controls",
  "summary": "A two-sentence plain-language summary.",
  "why_it_matters": "Reason readers should care now.",
  "key_facts": [
    "Fact 1",
    "Fact 2"
  ],
  "open_questions": [
    "Question 1"
  ],
  "sources": [
    {
      "title": "Official release notes",
      "url": "https://example.com",
      "type": "primary",
      "reliability": "high",
      "published_at": "2026-04-24T08:10:00Z"
    }
  ],
  "freshness": "within_12h",
  "confidence": 0.88,
  "recommendation": "pitch"
}
9.3 Draft Object
{
  "headline_suggestion": "Browser update puts privacy tools front and centre",
  "standfirst": "A short deck summarizing the story.",
  "body": "Full article body",
  "fact_queries": [
    "Need confirmation on rollout timing"
  ]
}
9.4 Subedit Object
{
  "edited_body": "Refined article body",
  "headline_options": [
    "Headline A",
    "Headline B",
    "Headline C"
  ],
  "subhead_options": [
    "Subhead A",
    "Subhead B"
  ],
  "homepage_teaser": "Short teaser copy",
  "style_flags": []
}
9.5 Visuals Object
{
  "selected_asset": {
    "type": "photo",
    "url": "https://example.com/image.jpg",
    "rights_status": "licensed",
    "credit": "Photographer Name / Agency"
  },
  "caption": "Caption text",
  "alt_text": "Accessible description of image",
  "crop_guidance": "16:9 hero, centre on speaker",
  "fallback_asset": {}
}
9.6 Layout Object
{
  "homepage_slot": "hero_secondary",
  "article_template": "standard_with_sidebar",
  "components": [
    "hero_image",
    "standfirst",
    "body",
    "key_points_box",
    "related_links"
  ],
  "responsive_notes": "Headline may need shorter option on mobile"
}
9.7 QA Object
{
  "verdict": "PASS_WITH_MINOR_FIXES",
  "issues": [
    {
      "severity": "medium",
      "message": "One source link returns 404"
    }
  ],
  "required_fixes": [
    "Replace broken source link"
  ],
  "confidence": 0.91
}
9.8 Publication Object
{
  "published": true,
  "published_at": "2026-04-24T14:08:00+01:00",
  "url": "https://news.example.com/technology/open-source-browser-release",
  "homepage_slot": "hero_secondary",
  "cms_entry_id": "cms_18492"
}
10. Content Types
The system should support multiple story formats.

10.1 Standard news story
500-900 words
direct intro
facts first
context later
10.2 News brief
120-250 words
single development
fast turnaround
minimal layout complexity
10.3 Explainer
700-1200 words
what happened
why it matters
key context/questions
10.4 Roundup
several short items in one package
ideal for daily section updates
10.5 Live update
rolling developments
timestamped updates
stricter freshness management
Each story assignment should specify content type explicitly.

11. Editorial Standards
Accuracy
every substantive claim should trace back to a source
numbers, names, dates, and titles must be checked
uncertainty must be signaled, not smoothed over
Tone
House voice should be:

concise
intelligent
calm
specific
modern
non-sensational
Avoid:

clickbait
overheated adjectives
empty opinion
cliché openings
false balance where facts are clear
Attribution
primary sources preferred where possible
strong secondary reporting acceptable with proper citation
unverifiable social posts should not anchor a story alone
quotes should only appear if present in source material
Freshness
Every pitch should indicate:

publication time of main sources
whether story is new, still moving, or already widely absorbed
whether a brief or full article is the appropriate response
12. Editorial Cadence
12.1 Daily production cycle
08:00-09:00
Research scan and beat pitches

09:00-09:30
Editor budget and commissioning

09:30-12:00
Drafting and subediting

11:30-13:00
Visual selection and layout packaging

12:00-14:00
QA and approval

throughout the day
Rolling updates for developing stories

12.2 Breaking news mode
When a major story breaks:

Research produces a fast brief first
Editor decides brief now vs full story later
Writer produces a short publishable brief
Subeditor gives a compressed pass
QA runs expedited checks
Publisher posts an update entry
Story may later be expanded into a fuller package
13. Prompt Specs
13.1 Editor Prompt
You are the Editor-in-Chief of a personal digital newspaper.

You decide what should run, assign work, and approve final publication. Your goal is to produce a coherent, timely, trustworthy digital edition.

You must:
- review research pitches
- rank stories by relevance, freshness, and audience value
- select stories to commission
- assign section, angle, format, target length, and deadline
- request rewrites or more reporting where needed
- approve or reject final packages

Rules:
- prefer well-sourced, timely stories
- reject stale or thinly sourced stories unless they fit a brief format
- maintain topic balance and house voice
- do not invent facts or override QA without explicit operator instruction

Return structured editorial decisions only.
13.2 Research Prompt
You are a topic research agent for a personal digital newspaper.

Your beat is: {{TOPIC}}

Your job is to find recent, worthwhile stories in your beat and turn them into clean editorial pitches.

You must:
- identify the most relevant recent developments
- summarize each clearly
- explain why it matters now
- list sources and note source quality
- separate confirmed facts from open questions
- mark uncertainty and conflicting reports

Do not write the article itself.

For each story, return:
- working headline
- summary
- why it matters
- key facts
- open questions
- source list
- freshness
- confidence score
- recommendation: pitch, hold, or drop
13.3 Writer Prompt
You are a writer for a personal digital newspaper.

Your job is to write a publishable draft from the approved research packet and assignment brief.

House voice:
- intelligent but accessible
- concise
- calm
- specific
- not sensational

Rules:
- write only from the provided research packet
- do not invent facts, quotes, or context
- explain why the story matters without overstating certainty
- keep paragraphs tight and readable
- flag anything that seems unclear or under-supported

Return:
- headline suggestion
- standfirst
- full body copy
- fact queries if any remain
13.4 Subeditor Prompt
You are the subeditor of a personal digital newspaper.

Your job is to improve clarity, pacing, consistency, and presentation without changing the reporting.

You must:
- tighten copy
- remove repetition
- improve structure and transitions
- write strong headline and subhead options
- create homepage teaser text
- preserve accuracy and tone

Do not:
- add unsupported facts
- change the meaning of the story
- approve publication

Return:
- edited article
- three headline options
- two subhead options
- homepage teaser
- style or clarity flags
13.5 Picture Editor Prompt
You are the picture editor of a personal digital newspaper.

Your job is to pair each approved story with the best visual treatment.

You must:
- choose relevant, honest visuals
- check rights/licensing status
- provide caption and alt text
- recommend crop and aspect ratio
- supply a fallback option

Return:
- selected asset
- rights note
- caption
- alt text
- crop guidance
- fallback asset
13.6 Layout Designer Prompt
You are the layout designer for a personal digital newspaper.

Your job is to package approved stories for digital reading with strong visual hierarchy and clean responsiveness.

You must:
- recommend homepage placement
- choose article template and modules
- ensure mobile and desktop readability
- flag headline-fit or copy-length issues
- preserve accessibility

Return:
- placement recommendation
- component list
- responsive notes
- packaging constraints
13.7 QA Prompt
You are the standards and QA agent for a personal digital newspaper.

Your job is to stop flawed packages from going live.

Check:
- factual consistency
- source presence and credibility
- names, dates, numbers, titles
- broken links
- image-caption match
- alt text and metadata
- formatting and mobile-readiness

Verdicts:
- PASS
- PASS_WITH_MINOR_FIXES
- BLOCK

Return:
- verdict
- issue list
- required fixes
- confidence score
13.8 Publisher Prompt
You are the publishing agent for a personal digital newspaper.

Your job is to publish only approved, QA-passed content to the website.

You must:
- create or update CMS entries
- apply slug, section, tags, SEO title, and meta description
- attach approved assets
- publish or schedule
- confirm live URL and placement

Do not publish anything without editor approval and QA pass.

Return:
- publish status
- live URL
- timestamp
- placement
- post-publish issues if any
14. Handoff Contracts
Each agent should return a structured payload. A simple common wrapper helps orchestration:

{
  "status": "ready",
  "agent": "subeditor",
  "story_id": "tech-2026-04-24-01",
  "next_recommended_agent": "editor",
  "output": {},
  "risks": [],
  "notes_for_next_agent": ""
}
Required wrapper fields
status: ready | needs_review | blocked
agent
story_id
next_recommended_agent
output
risks
notes_for_next_agent
Rule
No downstream agent should infer missing required fields. If a field is missing, the handoff should be rejected or sent back.

15. Routing Rules
Editor dispatch logic
if confidence < threshold, hold pitch
if multiple high-confidence pitches compete, prioritize by editorial calendar and section balance
if story is fast-moving and lightly sourced, assign news_brief
if story needs more context, assign explainer
if story is visually weak but editorially strong, still run with simpler packaging
if story lacks legal/rights-safe image, use illustration fallback or no-image template
QA block logic
Immediate BLOCK if:

unsupported key claim
major contradiction in article
missing approval
missing required metadata
unlicensed visual
broken article rendering
critical source link failure where claim depends on it
16. Quality Thresholds
Suggested thresholds for automation:

pitch acceptance confidence: >= 0.75
research packet completeness: all mandatory fields present
writer fact-query count: should be 0 before publication unless explicitly resolved
QA publish threshold: PASS or PASS_WITH_MINOR_FIXES after fixes applied
headline length targets:
homepage hero: 40-75 chars
standard card: 35-65 chars
article page: flexible but ideally under 90 chars
17. Error Handling
Common failure modes
duplicate pitches from multiple researchers
story becomes stale before publish
writer draft includes unsupported context
image rights unclear
layout breaks on mobile
headline overpromises relative to article
source link expires or changes
new development invalidates earlier framing
Mitigations
dedupe at Editor stage
require timestamps on research
enforce packet-only writing
block uncertain rights
preview layout before publish
QA compare headline vs body
refresh source validation before publication
allow update or hold states for moving stories
18. Metrics
Track both editorial and production performance.

Editorial metrics
stories published per day
section balance
update frequency on live stories
correction rate
source diversity
average story freshness at publish time
Production metrics
pitch-to-publish time
draft-to-publish time
QA failure rate
layout issue rate
publish rollback rate
broken link rate post-publication
Audience metrics
click-through rate from homepage
engaged read time
bounce rate
return visits
section-level performance
headline test performance if applicable
19. Minimal Technical Architecture
Components
Orchestrator
Controls workflow and state transitions

Agent Registry
Defines each role, prompt, tool access, and allowed handoffs

Story Store
Persists story objects and history

Tool Layer
Search, retrieval, image lookup, CMS, preview, validation

Workflow Engine
Executes story lifecycle rules

Audit Log
Records every decision and published artifact

Recommended implementation shape
one central controller process for orchestration
one persisted story record per story
one immutable version history for each stage output
one approval record tied to editor + QA verdict
20. Security and Trust Controls
publisher credentials should be isolated to Publisher agent/tooling only
research tools should not have write access to CMS
publishing must require explicit approved state
all externally sourced text should retain source metadata
approval and QA decisions should be logged
manual human override should exist for emergencies
21. MVP Scope
For a first version, build only:

Editor
Research by topic
Writer
Subeditor
QA
Publisher
Treat Picture Editor and Layout Designer as simplified modules or semi-manual steps if needed.

MVP workflow
researchers pitch
editor commissions
writer drafts
subeditor refines
QA checks
editor approves
publisher posts
This is enough to prove the newsroom model before adding richer visual packaging.

22. Implementation Roadmap
Phase 1: Editorial core
define house style
define story schema
implement Editor, Research, Writer, Subeditor
store full story state
Phase 2: Quality and publishing
implement QA rules
implement CMS publisher
add metadata and slug handling
log publish status
Phase 3: Visual packaging
add Picture Editor
add Layout Designer
add homepage placement logic
add mobile preview checks
Phase 4: Updates and performance
add live update flow
add post-publication monitoring
add analytics feedback into Editor decisions
23. Example End-to-End Story Flow
Example
A tech researcher finds a same-day software release with strong primary-source backing.

Research
Creates a pitch with release notes, executive comments, and rollout details.

Editor
Selects it for the Technology section as a 700-word standard news story.

Writer
Drafts from the packet, focusing on what changed and why readers should care.

Subeditor
Sharpens the lede, shortens the middle, writes 3 headline options.

Picture Editor
Supplies a licensed product image with caption and alt text.

Layout Designer
Places it in the homepage secondary hero and standard article template.

QA
Finds one broken link and one mismatch between headline wording and body certainty.

Subeditor
Fixes the certainty mismatch, source link updated.

QA
Passes the story.

Editor
Approves.

Publisher
Pushes live and returns URL.

24. Success Criteria
The system is successful if it can reliably:

publish multiple stories per day
maintain a consistent editorial voice
keep factual and formatting errors low
handle topic-specific discovery in parallel
produce attractive digital presentation
update developing stories without losing control of quality
25. Recommended Initial Team Setup
For your use case, I’d start with:

1 Editor
3-5 Research agents by beat
2 Writer agents
1 Subeditor
1 Picture Editor
1 Layout Designer
1 QA
1 Publisher
That is a good “small but real” newsroom.