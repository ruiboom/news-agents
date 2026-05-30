# Personal Digital Newspaper

An editor-led multi-agent newsroom that publishes a personal digital newspaper to a local Astro site. Built from [newsgents-spec.md](newsgents-spec.md).

---

## Status at a glance

| | |
|---|---|
| Stack | Python 3.11+ + [`claude-agent-sdk`](https://pypi.org/project/claude-agent-sdk/) / Astro 4 |
| Agents wired | All 8 (Editor, Research, Writer, Subeditor, Picture Editor, Layout Designer, QA, Publisher) |
| Offline tests | 7 passing (schemas, state machine, handoff parser) |
| Astro build | Passing with sample article |
| Live end-to-end run | ⚠️ Single-beat research confirmed; full edition not yet confirmed |
| Phases complete | 0, 1, 2, 3, 5 (Phase 4 deferred) |

---

## What's built

### Core Python package (`newsroom/`)

- **`schemas.py`** — Pydantic v2 models for every stage output (spec §9) and the §14 handoff envelope. Enums for `StoryStatus`, `StoryFormat`, `Freshness`, `Priority`, `HomepageSlot`, `ArticleTemplate`, `QAVerdict`, `AgentRole`.
- **`state.py`** — `StoryStore` persists one JSON file per story; `_TRANSITIONS` table enforces which agent role may move a story between which states (spec §7.2, §8). Prohibited handoffs raise `StateError`.
- **`handoff.py`** — Extracts and validates the §14 JSON wrapper from each agent reply. Rejects malformed handoffs with a retry-friendly message.
- **`audit.py`** — JSONL audit log per edition under `logs/` with typed helpers for every event (agent_call_start/end, transition, publish, reject, error).
- **`orchestrator.py`** — `run_edition()` drives the pipeline: research → commission → (draft → subedit → visuals → layout → qa → approve → publish) per story. CLI: `python -m newsroom.orchestrator`.
- **`agents/`** — One module per agent. Each exposes a single `async` public function (`pitch`, `draft`, `edit`, `commission`, `approve`, `select`, `design`, `review`, `directive`) that wraps a single-turn POST to a local Ollama server (`/api/chat` with `format: "json"`) using its system prompt.
- **`tools/`**
  - `cms.py` — writes Markdown + YAML frontmatter into `site/src/content/articles/{slug}.md`; idempotent by slug
  - `unsplash.py` — licensed photo search + download; gracefully returns `[]` if no `UNSPLASH_ACCESS_KEY`
  - `web.py` — DuckDuckGo search + httpx link-reachability checks. Used by Research (pre-fetched candidates) and QA (pre-checked source URLs) since the local model has no built-in web tools
- **`prompts/`** — 8 system prompts seeded from spec §13 with the §14 wrapper contract appended.

### Configuration (`config/`)

- `beats.yaml` — 5 starter beats (world, technology, business, science, culture) with `section_prefix` and `priority`; edition defaults
- `house_style.md` — house voice rules from spec §11, loaded into Writer + Editor + Subeditor prompts at runtime
- `thresholds.yaml` — pitch confidence floor (0.75), headline-length bands, per-format word targets, QA block conditions

### Astro site (`site/`)

- Content collection `articles` with Zod schema mapping the subset of story fields needed to render
- Homepage driven by `homepage_slot` (hero_primary, hero_secondary, lead_section, standard_card) + overflow
- Section index pages at `/{section}` and article pages at `/{section}/{slug}`
- `Base.astro` layout, `Card.astro` component, one stylesheet
- Sample article at `site/src/content/articles/sample-welcome.md` to prove the build works end-to-end

### Ops

- `bin/daily-edition.sh` — cron wrapper that loads `.env`, runs the orchestrator, rebuilds the site, and appends to `logs/cron-{date}.log`
- `.env.example` with `ANTHROPIC_API_KEY`, `UNSPLASH_ACCESS_KEY`, `NEWSROOM_MODEL`, site/logs/stories paths

### Tests (`tests/`)

7 offline tests covering:
- Research packet validation (accepts valid, rejects zero-source)
- Story JSON round-trip through `StoryStore`
- State machine: correct role passes, wrong role raises
- Handoff parser on fenced-JSON output
- Missing-fields rejection
- QA verdict enum

No network, no API key — runs in well under 1s.

### Docs

- [README.md](README.md) — this file
- [CLAUDE.md](CLAUDE.md) — project instructions for future Claude Code sessions
- [RUNBOOK.md](RUNBOOK.md) — how to inspect, debug, and recover runs
- [newsgents-spec.md](newsgents-spec.md) — original product spec

### Design decisions locked in

- **Python + Claude Agent SDK** (not TypeScript, not direct Anthropic SDK)
- **Local static Astro site** as publish target (not a CMS, not a DB)
- **File-per-story JSON state** (not SQLite/Postgres) — git-diffable, auditable
- **Python drives agent flow**, agents don't delegate directly — keeps §7.3 prohibited handoffs structurally impossible
- **Publisher emits a directive**; Python writes files — secret isolation per spec §20
- **Serial research** (not parallel) — N concurrent `claude` subprocesses is fragile

---

## Quick start

```bash
# 1. Python deps
python3 -m venv .venv
. .venv/bin/activate
pip install -e .

# 2. Astro deps
cd site && npm install && cd ..

# 3. Env
cp .env.example .env
# edit .env and paste your ANTHROPIC_API_KEY

# 4. Verify offline
python -m pytest tests/
cd site && npm run build && cd ..

# 5. Dry run the pipeline (no files written to site/)
python -m newsroom.orchestrator --beats technology --time-window 24h --dry-run

# 6. Real run
python -m newsroom.orchestrator --beats technology --time-window 24h

# 7. View the site
cd site && npm run dev
```

Inspect a run:

```bash
tail -f logs/edition-*.jsonl | jq
jq . stories/tech-2026-*.json
```

---

## Architecture (brief)

```
          research (per beat)
                 ▼
              editor (commission)
                 ▼
       per story, in order:
          writer → subeditor → picture_editor → layout_designer
                 ▼
              qa ──BLOCK──▶ editor (hold or resend)
                 ▼ PASS
              editor (approve)
                 ▼
              publisher (directive)
                 ▼
          Python writes site/src/content/articles/{slug}.md
```

Each arrow is a state-machine transition gated by `StoryStore.transition()` with the role enforced against the table in [`newsroom/state.py`](newsroom/state.py). Every agent reply must carry the §14 JSON wrapper; [`newsroom/handoff.py`](newsroom/handoff.py) rejects malformed ones.

---

## What's next

### Quick wins (half-day or less each)

1. **Auto-retry Subeditor on QA BLOCK.** Currently stories just sit in `qa_blocked`. Loop through `required_fixes` back to Subeditor, then re-enter QA. Needs a retry counter (max 2).
2. **CLI `--story-id` flag** to resume a single story (e.g. after a fix) instead of a full edition.
3. **Dedupe at commission time.** Simple normalised-title hash across all pitches before Editor sees them.
4. **Hard-enforce pitch confidence threshold** in Python (currently only in Editor prompt). Drop any pitch with confidence < 0.75 before the Editor even sees it.
5. **`python -m newsroom` shortcut.** Add `newsroom/__main__.py` that imports from orchestrator.
6. **Preview command.** `python -m newsroom.preview` runs `astro dev` and opens the browser.
7. **Morning summary.** After a run, print a table: published / held / blocked with one-line reason each.
8. **`--max-stories` and `--max-per-beat`** CLI flags to cap edition size (currently only in `beats.yaml`).
9. **Swap model per agent.** Cheap models for picture editor / layout designer / publisher directive; stronger for writer / editor. Env vars like `NEWSROOM_WRITER_MODEL`.
10. **Fact-query gate.** Block Writer → Subeditor transition if `draft.fact_queries` is non-empty; force Writer to resolve or pass through as open questions.
11. **Run the smoke test for real.** Full edition over 2-3 beats, iterate on prompts where output drifts from the §14 wrapper.

### Phase 4 features (deferred)

- **Live-update flow** (spec §12.2) — detect when a developing story's research packet has new facts; re-enter a condensed pipeline that updates the existing Markdown file in place with `updated_at` stamped.
- **Breaking news mode** — `--urgent` flag that short-circuits to a news_brief format, tighter deadlines, expedited QA.
- **Topic-balance enforcement** — if the edition is 4/5 technology, push the Editor to hold tech stories or surface other beats.

### Bigger improvements

**Editorial**
- **Audience Editor agent** (spec §4 future) — produce newsletter + social copy per story
- **Opinion Editor agent** — commentary pieces, sourced-but-stylized
- **Archive Curator** — resurface evergreen content when a news hook connects
- **Translation Agent** — multilingual output for each story

**Production**
- **Analytics feedback loop** — read (stub) metrics, feed back into Editor commissioning decisions (what readers engaged with)
- **Human approval gates** — optional `--require-approval` that pauses at Editor commission and final approve; CLI prompt or a tiny web UI
- **Replay from audit log** — rehydrate a run to a specific story state for debugging

**Quality**
- **Embedding-based dedup** across beats and across days (avoid resurrecting yesterday's story)
- **Per-story eval harness** — given a known packet, does Writer produce a draft that matches the style guide? Scorecards for tone, fact-count-vs-packet, headline-vs-body certainty
- **Headline-fit mechanical check** — fail the build if any headline exceeds its slot's `article_page` band

**Tooling / architecture**
- **MCP server per tool domain** (unsplash, cms, preview) so agents can call them directly instead of Python pre-fetching
- **Prompt caching** for Editor — the house style + handoffs graph are stable; cache across approve calls within an edition
- **Batch API** — when running many stories, use Anthropic's batch endpoint for writer/subeditor to cut cost
- **Move to claude-haiku-4-5** for high-volume low-judgment steps (Publisher directive, Layout Designer for simple cards)

**UX**
- **Editor web UI** — inspect `stories/*.json`, kill/archive a story, trigger a targeted re-run
- **RSS + newsletter output** — generate alongside the static site

**Rendering**
- **Proper Open Graph / Twitter meta** per article page
- **Image optimization** — Astro's `<Image>` component with multiple sizes
- **Dark mode** stylesheet

### Known gaps (not bugs, explicit choices for MVP)

- Re-running the orchestrator creates **new** stories; it does not update existing ones (Phase 4).
- Picture Editor gracefully degrades to placeholder without `UNSPLASH_ACCESS_KEY` — no alternative image source yet.
- Layout Designer's `responsive_notes` are advisory; the renderer doesn't enforce them.
- Editor's topic-balance logic is prompt-only, not mechanical.
- Audit log is append-only text; no summary/query tool.

---

## Troubleshooting

See [RUNBOOK.md](RUNBOOK.md) for the full playbook. Common issues:

- **Subprocess exit code 1 from the SDK** — now captured per agent via `stderr` callback and surfaced in the audit log under `error` events. Tail `logs/edition-*.jsonl | jq 'select(.event=="error")'`.
- **Story stuck in `qa_blocked`** — `stories/{id}.json` → `qa.issues`. Auto-retry loop is a quick win (see above); for now manual.
- **Astro build fails** — usually a Markdown file with invalid frontmatter. Delete the bad `site/src/content/articles/*.md`, re-run.

---

## Project layout

```
newsgents-spec.md            # the original spec
README.md / CLAUDE.md / RUNBOOK.md

pyproject.toml
.env.example
.gitignore

newsroom/                    # Python package
├── orchestrator.py          # run_edition() + CLI
├── schemas.py               # Pydantic models (spec §9, §14)
├── state.py                 # StoryStore + state machine (spec §8)
├── handoff.py               # §14 wrapper parse/validate
├── audit.py                 # JSONL audit log
├── agents/                  # 8 agents + shared base
├── tools/                   # cms writer + unsplash client
└── prompts/                 # 8 system prompts (spec §13)

config/
├── beats.yaml               # beat definitions
├── house_style.md           # house voice (spec §11)
└── thresholds.yaml          # pitch/headline/QA thresholds (spec §16)

site/                        # Astro project
├── astro.config.mjs
├── src/
│   ├── content/articles/    # ← Publisher writes Markdown here
│   ├── content/config.ts    # content collection schema
│   ├── pages/               # homepage + section + article
│   ├── layouts/Base.astro
│   └── components/Card.astro
└── public/
    ├── styles.css
    └── images/              # ← hero images downloaded here

stories/                     # one JSON file per story (state + history)
logs/                        # JSONL audit logs
archive/                     # rotated prior editions
bin/daily-edition.sh         # cron wrapper
tests/                       # offline tests
```
