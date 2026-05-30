"""Context-var broadcaster so agents can emit events without explicit plumbing.

The orchestrator sets a broadcaster before each agent call; `_collect()` and
other agent-side code can `broadcast("agent_message", text=...)` to surface
progress to the UI (via the audit log). Default is a no-op.
"""
from __future__ import annotations

import contextvars
from typing import Any, Callable

Broadcaster = Callable[..., None]

_current: contextvars.ContextVar[Broadcaster | None] = contextvars.ContextVar(
    "newsroom_broadcaster", default=None
)


def set_broadcaster(fn: Broadcaster | None) -> None:
    """Install a broadcaster for the current async context."""
    _current.set(fn)


def broadcast(event: str, **data: Any) -> None:
    fn = _current.get()
    if fn is None:
        return
    try:
        fn(event, **data)
    except Exception:
        # Never let a UI broadcast fail an agent call.
        pass
