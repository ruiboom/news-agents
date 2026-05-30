"""Shared helpers for agent runners.

Each agent is a thin wrapper around `run_agent()`. Inference goes through a
local Ollama server over HTTP — Python drives the flow between agents so the
state machine and audit log stay authoritative.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

from newsroom.broadcast import broadcast
from newsroom.handoff import HandoffRejected, ParsedHandoff, parse_handoff, rejection_message
from newsroom.schemas import AgentRole, HandoffEnvelope

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"
CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "config"


def load_prompt(name: str) -> str:
    return (PROMPTS_DIR / f"{name}.md").read_text()


def load_house_style() -> str:
    return (CONFIG_DIR / "house_style.md").read_text()


_DEFAULT_MODEL = "gemma4:31b"


def _ollama_host() -> str:
    return os.environ.get("NEWSROOM_OLLAMA_HOST", "http://localhost:11434").rstrip("/")


def model_for(role: AgentRole | str) -> str:
    """Resolve the model to use for a given agent role.

    Priority: NEWSROOM_{ROLE}_MODEL → NEWSROOM_MODEL → _DEFAULT_MODEL.
    So you can e.g. set NEWSROOM_WRITER_MODEL=qwen3-coder:30b to swap a single
    role onto a different locally-installed model.
    """
    role_key = role.value if hasattr(role, "value") else str(role)
    specific = os.environ.get(f"NEWSROOM_{role_key.upper()}_MODEL")
    return specific or os.environ.get("NEWSROOM_MODEL") or _DEFAULT_MODEL


async def _collect(prompt: str, *, system_prompt: str, model: str | None = None) -> str:
    """Run a single-turn Ollama chat call and return the assembled assistant text.

    Streams chunks so `broadcast()` can fire per delta (live-typing UX).
    Uses `format: "json"` so the model is constrained to emit a JSON object —
    `parse_handoff` then validates the §14 envelope.
    """
    body = {
        "model": model or _DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "format": "json",
        "stream": True,
        "keep_alive": "30m",
        "options": {
            "temperature": 0.4,
            "num_ctx": 16384,
            "num_predict": 8192,
        },
    }
    timeout = httpx.Timeout(connect=10.0, read=600.0, write=30.0, pool=10.0)
    parts: list[str] = []
    last_error: str | None = None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST", f"{_ollama_host()}/api/chat", json=body
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "error" in chunk:
                        last_error = str(chunk["error"])
                        continue
                    delta = (chunk.get("message") or {}).get("content") or ""
                    if delta:
                        parts.append(delta)
                        broadcast("agent_message", text=delta)
                    if chunk.get("done"):
                        break
    except httpx.HTTPError as e:
        raise RuntimeError(
            f"Ollama HTTP error: {e}\n---last partial---\n{''.join(parts)[-800:]}"
        ) from e
    if last_error:
        raise RuntimeError(f"Ollama returned error: {last_error}")
    return "".join(parts).strip()


async def run_agent(
    role: AgentRole,
    user_prompt: str,
    *,
    system_prompt: str,
    model: str | None = None,
    max_retries: int = 2,
) -> ParsedHandoff:
    """Run an agent and return its validated handoff.

    Retries up to `max_retries` times on HandoffRejected by feeding the rejection
    message back. Caller handles the final failure.
    """
    prompt = user_prompt
    last_err: Exception | None = None
    effective_model = model or model_for(role)
    for _ in range(max_retries + 1):
        raw = await _collect(prompt, system_prompt=system_prompt, model=effective_model)
        try:
            handoff = parse_handoff(raw)
            if handoff.envelope.agent != role:
                raise HandoffRejected(
                    f"agent field mismatch: expected {role.value}, got {handoff.envelope.agent}"
                )
            return handoff
        except HandoffRejected as e:
            last_err = e
            prompt = f"{user_prompt}\n\n{rejection_message(str(e))}"
    assert last_err is not None
    raise last_err


def envelope_output(env: HandoffEnvelope) -> dict:
    """Convenience accessor."""
    return env.output or {}
