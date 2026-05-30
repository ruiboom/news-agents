# CLAUDE.md

Project instructions for future Claude Code sessions working in this repo.

## What this project is

An 8-agent editor-led newsroom that publishes a personal digital newspaper
to a static Astro site. The canonical spec is [newsgents-spec.md](newsgents-spec.md);
the concrete requirements derived from it are in
[`/Users/ruiteimao/.claude/plans/this-folder-contains-a-sleepy-eich.md`](/Users/ruiteimao/.claude/plans/this-folder-contains-a-sleepy-eich.md).

## Architecture in one paragraph

Python orchestrator in [newsroom/orchestrator.py](newsroom/orchestrator.py) runs
the story lifecycle (spec §8). Each agent is a single-turn POST to a local
Ollama server (`/api/chat` with `format: "json"`) wrapped in
[newsroom/agents/base.py](newsroom/agents/base.py). Agents return JSON in the
§14 handoff envelope; [newsroom/handoff.py](newsroom/handoff.py) validates.
[newsroom/state.py](newsroom/state.py) enforces allowed transitions (spec §7.2/7.3)
per agent role. Story objects persist as JSON under `stories/`. Audit trail is
JSONL under `logs/`. Publisher emits a directive; Python writes Markdown +
frontmatter into `site/src/content/articles/{slug}.md`.

## Key decisions (locked — don't re-litigate without asking)

- Python + local Ollama HTTP (`gemma4:31b` by default; was Claude Agent SDK)
- Local static Astro site as the publish target (not a CMS, not a DB)
- File-per-story JSON state (not SQLite/Postgres)
- Python drives agent-to-agent flow; agents don't delegate directly
- Publisher agent emits a *directive*; Python writes files (secret isolation)
- All 8 spec agents wired from day one (not MVP-6)

## Development commands

```bash
# Python
. .venv/bin/activate
python -m pytest tests/
python -m newsroom.orchestrator --dry-run

# Astro
cd site && npm run dev    # dev server
cd site && npm run build  # static build
```

## Style notes for code in this repo

- Pydantic v2 (`model_validate`, `model_dump_json`, `Field`).
- Async everywhere in agents/ and orchestrator.
- Every agent file has ONE public async function (+ private helpers).
- State transitions always go through `StoryStore.transition()` with the role
  — never `setattr(story, 'status', ...)` directly.
- Prompts are authored in `newsroom/prompts/*.md` and loaded at runtime.
  The §14 handoff wrapper spec is included at the end of every prompt.

## Don't

- Don't reintroduce remote LLM SDKs (Anthropic, OpenAI, etc.) — inference must run through the local Ollama HTTP path during the testing phase.
- Don't let any non-Publisher agent write to `site/` directly.
- Don't bypass `StoryStore.transition()` for state changes.
- Don't strip the handoff envelope — agents must always emit the wrapper.
- Don't widen `_TRANSITIONS` in state.py without re-reading spec §7/§8.

## Known limitations (not bugs)

- No auto-update flow yet (Phase 4). A second run creates new stories, not
  updates to existing ones.
- No dedupe across research agents yet — relies on Editor to spot overlaps.
- Picture Editor gracefully degrades to placeholder if UNSPLASH_ACCESS_KEY is
  missing or candidates are empty.
- Headline-fit is advisory from Layout Designer — not enforced by code.
