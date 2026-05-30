#!/usr/bin/env bash
# run.sh — one-command smoke test for the newsroom.
#
# Usage:
#   ./run.sh                    # live run: 1 beat, up to 2 stories, then build + preview
#   ./run.sh --dry-run          # run all agents but don't write to site/
#   ./run.sh --beats tech,sci   # pick beats
#   ./run.sh --no-preview       # skip starting the dev server at the end
#   ./run.sh --no-ui            # don't spawn the live reasoning UI
#   ./run.sh --ui-port 4400     # change the UI port (default 4322)
#   ./run.sh --help             # show this header
set -euo pipefail

cd "$(dirname "$0")"

BEATS="technology"
MAX_PER_BEAT=2
MAX_STORIES=2
TIME_WINDOW="24h"
DRY_RUN=""
OPEN_PREVIEW=1
LIVE_UI=1
UI_PORT=4322

while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run)    DRY_RUN="--dry-run"; shift ;;
    --beats)      BEATS="$2"; shift 2 ;;
    --time-window) TIME_WINDOW="$2"; shift 2 ;;
    --max-per-beat) MAX_PER_BEAT="$2"; shift 2 ;;
    --max-stories)  MAX_STORIES="$2"; shift 2 ;;
    --no-preview) OPEN_PREVIEW=0; shift ;;
    --no-ui)      LIVE_UI=0; shift ;;
    --ui-port)    UI_PORT="$2"; shift 2 ;;
    --help|-h)    sed -n '2,12p' "$0"; exit 0 ;;
    *)            echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done

# ---- checks ----
if [ ! -f .env ]; then
  echo "✗ no .env file found. Copy .env.example → .env and set ANTHROPIC_API_KEY." >&2
  exit 1
fi
if [ ! -d .venv ]; then
  echo "→ creating venv"
  python3 -m venv .venv
  # shellcheck disable=SC1091
  . .venv/bin/activate
  pip install -q --upgrade pip
  pip install -q -e .
else
  # shellcheck disable=SC1091
  . .venv/bin/activate
fi
if [ ! -d site/node_modules ]; then
  echo "→ installing astro deps"
  (cd site && npm install --silent)
fi

# shellcheck disable=SC1091
set -a; . ./.env; set +a

if [ -z "${ANTHROPIC_API_KEY:-}" ] || [ "${ANTHROPIC_API_KEY}" = "sk-ant-..." ]; then
  echo "✗ ANTHROPIC_API_KEY is not set in .env" >&2
  exit 1
fi

# ---- tests (fast) ----
echo "→ running offline tests"
python -m pytest tests/ -q

# ---- live UI (background) ----
UI_PID=""
cleanup() { [ -n "$UI_PID" ] && kill "$UI_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM

if [ "$LIVE_UI" = "1" ]; then
  echo "→ live UI: http://localhost:$UI_PORT"
  python -m newsroom.ui --port "$UI_PORT" > /tmp/newsroom-ui.log 2>&1 &
  UI_PID=$!
  sleep 0.4
  if command -v open >/dev/null 2>&1; then
    open "http://localhost:$UI_PORT" || true
  fi
fi

# ---- orchestrator ----
echo "→ running newsroom${DRY_RUN:+ (dry-run)}: beats=$BEATS max_per_beat=$MAX_PER_BEAT max_stories=$MAX_STORIES window=$TIME_WINDOW"
python -m newsroom \
  --beats "$BEATS" \
  --time-window "$TIME_WINDOW" \
  --max-per-beat "$MAX_PER_BEAT" \
  --max-stories "$MAX_STORIES" \
  $DRY_RUN

# ---- build + preview ----
if [ -z "$DRY_RUN" ]; then
  PUBLISHED_COUNT=$(find site/src/content/articles -maxdepth 1 -name '*.md' 2>/dev/null | wc -l | tr -d ' ')
  echo "→ site articles present: $PUBLISHED_COUNT"
  echo "→ astro build"
  (cd site && npm run build --silent)
  if [ "$OPEN_PREVIEW" = "1" ]; then
    echo "→ opening preview at http://localhost:4321 (ctrl-C to stop)"
    python -m newsroom.preview
  else
    echo "→ site/dist built. Run 'python -m newsroom.preview' to view."
  fi
fi
