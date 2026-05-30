# Operations Runbook

Short guide for running, debugging, and recovering the newsroom.

## First run (smoke test)

```bash
. .venv/bin/activate
export ANTHROPIC_API_KEY=sk-ant-...         # or put in .env
python -m newsroom.orchestrator --beats technology --time-window 24h --dry-run
```

Check:
- `logs/edition-*.jsonl` contains `research_pitches`, `commission_complete`,
  and per-story `agent_call_start/end` entries.
- `stories/*.json` holds at least one story reaching `visuals_ready` or
  `layout_ready` status.
- No articles written to `site/src/content/articles/` (dry-run).

Then drop `--dry-run` and run again to actually publish.

## Where to look when something is off

| Symptom | Look here |
|---|---|
| Nothing happens | `logs/*.jsonl` — check `research_pitches count=0`; beats may be returning nothing |
| `HandoffRejected` in audit log | Agent ignored the §14 wrapper — inspect `prompt_preview`, tighten `newsroom/prompts/{agent}.md` |
| Story stuck in `qa_blocked` | `stories/{id}.json` → `qa.issues` — apply fixes manually or re-run the pipeline for that story |
| Article missing on site | `site/src/content/articles/{slug}.md` exists? If yes, `cd site && npm run build` to regenerate |
| Wrong image | `stories/{id}.json` → `visuals.selected_asset.url`; rerun Picture Editor or swap manually |

## Inspect a story end-to-end

```bash
jq . stories/tech-2026-04-24-some-story.json | less
```

The `history` array shows every transition and attachment in order. The
published article (if any) is at `site/src/content/articles/{slug}.md`.

## Kill a bad story (before it publishes)

```bash
# remove from content collection (if already written)
rm site/src/content/articles/{slug}.md

# archive the story state
python -c "from newsroom.state import StoryStore; StoryStore('stories').archive('{story_id}')"

cd site && npm run build
```

## Roll back a published article

Same as above — removing the `.md` file and rebuilding the site removes the
article. The story's JSON in `stories/` remains for audit.

## Common blockers

### Empty pitches
Research agent got no results. Causes:
- Network issue or DuckDuckGo (`ddgs`) rate-limited — retry, or swap backend in `newsroom/tools/web.py`
- Time window too narrow; try `--time-window 72h`
- Beat wording unclear — tune `config/beats.yaml` description

### QA blocks everything
Usually a prompt drift issue: QA is being too strict or the Writer is hallucinating.
- Inspect one blocked story's `qa.issues`
- Tighten Writer prompt to re-emphasize "only use facts in the packet"
- Lower severity threshold in `newsroom/prompts/qa.md` if issues are cosmetic

### Placeholder images only
`UNSPLASH_ACCESS_KEY` is missing or rate-limited (50/hr on free tier). Either
set the key in `.env` or accept placeholders.

### Astro build error after publish
Check the last-written Markdown file for:
- Unescaped quotes in YAML frontmatter
- Missing required field (see `site/src/content/config.ts`)
- `slug` field (reserved — must not be in frontmatter)

Delete the bad file and re-run the orchestrator if needed.

## Cron setup

Edit your crontab:

```bash
crontab -e
```

Add:

```
15 8 * * * /Users/ruiteimao/Documents/CLAUDE\ SANDBOXES/news-agents/bin/daily-edition.sh
```

Logs will accumulate in `logs/cron-YYYY-MM-DD.log`. Rotate or prune as needed.

## Safety rails

- Publisher is the ONLY agent that writes to `site/`. Research, Writer, QA
  etc. have no filesystem tools — this is enforced at tool registration.
- Editor is the only agent that approves. QA can BLOCK but not pass stories
  through to publish on its own.
- Re-running the orchestrator creates NEW stories. It does not overwrite
  existing published articles unless their slug collides.
