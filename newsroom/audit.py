"""Structured audit logging (spec §19, §20).

Every agent call, handoff, transition, and publish event is recorded as
one JSON line so runs can be replayed and debugged.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditLog:
    def __init__(self, logs_dir: str | Path, edition_id: str | None = None):
        self.logs_dir = Path(logs_dir)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.edition_id = edition_id or f"edition-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        self.path = self.logs_dir / f"{self.edition_id}.jsonl"

    def emit(self, event: str, **data: Any) -> None:
        line = {
            "at": _now(),
            "edition_id": self.edition_id,
            "event": event,
            **data,
        }
        with self.path.open("a") as f:
            f.write(json.dumps(line, default=str) + "\n")

    # convenience helpers
    def agent_call_start(self, agent: str, story_id: str | None, prompt_preview: str) -> None:
        self.emit("agent_call_start", agent=agent, story_id=story_id, prompt_preview=prompt_preview[:400])

    def agent_call_end(self, agent: str, story_id: str | None, ok: bool, detail: str = "") -> None:
        self.emit("agent_call_end", agent=agent, story_id=story_id, ok=ok, detail=detail[:1000])

    def handoff(self, from_agent: str, to_agent: str | None, story_id: str | None, status: str) -> None:
        self.emit("handoff", from_agent=from_agent, to_agent=to_agent, story_id=story_id, status=status)

    def transition(self, story_id: str, from_state: str, to_state: str, by: str) -> None:
        self.emit("transition", story_id=story_id, from_state=from_state, to_state=to_state, by=by)

    def publish(self, story_id: str, url: str, slot: str) -> None:
        self.emit("publish", story_id=story_id, url=url, slot=slot)

    def reject(self, agent: str, story_id: str | None, reason: str) -> None:
        self.emit("reject", agent=agent, story_id=story_id, reason=reason)

    def error(self, where: str, detail: str) -> None:
        self.emit("error", where=where, detail=detail[:2000])
