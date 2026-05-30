#!/usr/bin/env bash
# Daily edition cron wrapper.
#
# Example crontab (runs 08:15 local time every day):
#   15 8 * * * /Users/ruiteimao/Documents/CLAUDE\ SANDBOXES/news-agents/bin/daily-edition.sh
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Load .env so ANTHROPIC_API_KEY etc. are available under cron
if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

# Activate venv
# shellcheck disable=SC1091
. .venv/bin/activate

DATE_STAMP="$(date +%Y-%m-%d)"
LOG_FILE="logs/cron-${DATE_STAMP}.log"

{
  echo "=== daily edition start: $(date -u +%FT%TZ) ==="
  python -m newsroom.orchestrator --time-window 24h
  EXIT_CODE=$?
  echo "=== orchestrator exit: ${EXIT_CODE} ==="

  # Rebuild static site so new articles show up
  (cd site && npm run build)
  echo "=== site build exit: $? ==="
  echo "=== daily edition end: $(date -u +%FT%TZ) ==="
} >> "$LOG_FILE" 2>&1
