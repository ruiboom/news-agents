"""Live newsroom UI: tails the newest edition log and streams events via SSE.

Usage:
    python -m newsroom.ui                 # auto-pick newest logs/edition-*.jsonl
    python -m newsroom.ui --log path/to/specific.jsonl
    python -m newsroom.ui --port 4322

Then open http://localhost:4322 in a browser. The page auto-reconnects and
shows agent messages, transitions, and publishes as they happen.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = Path(os.environ.get("NEWSROOM_LOGS_DIR", ROOT / "logs"))


HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Newsroom — live</title>
<style>
:root {
  --bg: #0e0f12;
  --panel: #161820;
  --fg: #e7e7e4;
  --muted: #8a8f9c;
  --border: #23262e;
  --accent: #d86b4c;
  --research: #6cb3ff;
  --editor: #e07a7a;
  --writer: #9ae07a;
  --subeditor: #e0c97a;
  --picture_editor: #c48cff;
  --layout_designer: #7adad8;
  --qa: #f9d36b;
  --publisher: #ff9ec7;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 0;
  background: var(--bg); color: var(--fg);
  font: 13px/1.55 ui-monospace, "SF Mono", Menlo, Consolas, monospace;
}
header {
  position: sticky; top: 0;
  display: flex; align-items: center; gap: 1rem;
  padding: .75rem 1rem;
  background: var(--panel); border-bottom: 1px solid var(--border);
}
header h1 { margin: 0; font-size: 15px; font-weight: 600; letter-spacing: .02em; }
header .status { color: var(--muted); font-size: 12px; }
header .status.live::before { content: "●"; color: #7ad07a; margin-right: 6px; }
header .status.disconnected::before { content: "●"; color: #d86b4c; margin-right: 6px; }
header .filters { margin-left: auto; display: flex; gap: .75rem; }
header label { color: var(--muted); font-size: 12px; cursor: pointer; user-select: none; }
header input[type="checkbox"] { margin-right: 4px; vertical-align: middle; }

#feed {
  max-width: 1100px;
  margin: 0 auto;
  padding: 1rem;
}
.event {
  display: grid;
  grid-template-columns: 90px 120px 1fr;
  gap: 12px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--border);
  align-items: start;
}
.event.hidden { display: none; }
.event .t { color: var(--muted); font-size: 11px; }
.event .agent { font-weight: 600; text-transform: lowercase; }
.event .detail { color: var(--fg); word-wrap: break-word; white-space: pre-wrap; }
.event .detail.small { color: var(--muted); }
.event .meta { color: var(--muted); font-size: 11px; margin-top: 2px; }

.event.publish    { background: rgba(122, 208, 122, 0.05); }
.event.blocked    { background: rgba(216, 107, 76, 0.07); }
.event.error      { background: rgba(216, 107, 76, 0.10); color: #ffb9a6; }

.agent.research        { color: var(--research); }
.agent.editor          { color: var(--editor); }
.agent.writer          { color: var(--writer); }
.agent.subeditor       { color: var(--subeditor); }
.agent.picture_editor  { color: var(--picture_editor); }
.agent.layout_designer { color: var(--layout_designer); }
.agent.qa              { color: var(--qa); }
.agent.publisher       { color: var(--publisher); }

.kind {
  display: inline-block;
  padding: 1px 7px;
  border-radius: 3px;
  font-size: 11px;
  background: var(--border);
  color: var(--fg);
}
.empty {
  color: var(--muted);
  text-align: center;
  padding: 4rem 1rem;
}
details summary { cursor: pointer; color: var(--muted); }
details[open] summary { color: var(--fg); }
code { background: var(--panel); padding: 1px 4px; border-radius: 3px; }

.controls {
  background: var(--panel);
  border-bottom: 1px solid var(--border);
  padding: .85rem 1rem;
  display: grid;
  grid-template-columns: auto 1fr auto auto;
  gap: .5rem .75rem;
  align-items: center;
  max-width: 1100px;
  margin: 0 auto;
}
.controls label {
  color: var(--muted);
  font-size: 12px;
  letter-spacing: .03em;
  text-transform: uppercase;
}
.controls input[type="text"] {
  background: var(--bg);
  border: 1px solid var(--border);
  color: var(--fg);
  padding: .55rem .65rem;
  border-radius: 3px;
  font: inherit;
  width: 100%;
}
.controls input[type="text"]:focus {
  outline: none;
  border-color: var(--accent);
}
.controls button {
  background: var(--bg);
  border: 1px solid var(--border);
  color: var(--fg);
  padding: .55rem .9rem;
  border-radius: 3px;
  font: inherit;
  cursor: pointer;
}
.controls button:hover { border-color: var(--accent); color: var(--accent); }
.controls button:disabled { opacity: .4; cursor: not-allowed; }
.controls button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
.controls button.primary:hover { color: #fff; opacity: .9; }
.controls .row-1 { grid-column: 1 / -1; display: flex; gap: .5rem; align-items: center; }
.controls .row-2 { grid-column: 1 / -1; display: grid; grid-template-columns: auto 1fr auto; gap: .5rem; align-items: center; }
#run-status {
  font-size: 12px;
  color: var(--muted);
  margin-left: .5rem;
}
#run-status.busy { color: var(--accent); }
#run-status.busy::before { content: "● "; }
</style>
</head>
<body>
<header>
  <h1>🗞 newsroom — live feed</h1>
  <span id="status" class="status disconnected">connecting…</span>
  <div class="filters">
    <label><input type="checkbox" id="show-messages" checked> show agent reasoning</label>
    <label><input type="checkbox" id="autoscroll" checked> autoscroll</label>
  </div>
</header>
<section class="controls">
  <div class="row-1">
    <button id="btn-start" class="primary">▶ Start newsroom</button>
    <button id="btn-stop" disabled>■ Stop</button>
    <button id="btn-launch">🌐 Launch site</button>
    <span id="run-status">idle</span>
  </div>
  <div class="row-2">
    <label for="story-url">Story URL</label>
    <input type="text" id="story-url" placeholder="https://example.com/article-of-interest" />
    <button id="btn-url">→ Send to editor</button>
  </div>
</section>
<main id="feed">
  <div class="empty" id="empty">waiting for events… click <strong>Start newsroom</strong> or paste a URL above.</div>
</main>
<script>
const feed = document.getElementById('feed');
const empty = document.getElementById('empty');
const status = document.getElementById('status');
const showMessages = document.getElementById('show-messages');
const autoscroll = document.getElementById('autoscroll');

function fmtTime(iso) {
  try { return new Date(iso).toLocaleTimeString('en-GB', { hour12: false }); }
  catch (e) { return iso; }
}

const agentGlyph = {
  research: '🔎', editor: '✒️', writer: '✍️', subeditor: '✂️',
  picture_editor: '🖼', layout_designer: '📐', qa: '🧪', publisher: '📰',
};

function render(ev) {
  if (empty && empty.parentNode) empty.remove();

  const row = document.createElement('div');
  row.className = 'event';

  const agent = ev.agent || '';
  const eventKind = ev.event || '';
  if (eventKind === 'agent_message') row.classList.add('message');
  if (eventKind === 'story_blocked' || eventKind === 'story_sent_back' || eventKind === 'publisher_blocked') row.classList.add('blocked');
  if (eventKind === 'story_published' || eventKind === 'publish') row.classList.add('publish');
  if (eventKind === 'error' || eventKind === 'reject') row.classList.add('error');
  if (eventKind === 'agent_message' && !showMessages.checked) row.classList.add('hidden');

  const t = document.createElement('div'); t.className = 't'; t.textContent = fmtTime(ev.at);
  const a = document.createElement('div'); a.className = 'agent ' + agent; a.textContent = (agentGlyph[agent] || '·') + ' ' + (agent || '—');

  const d = document.createElement('div'); d.className = 'detail';

  let text = '';
  if (eventKind === 'agent_message') {
    text = ev.text || '';
    d.className = 'detail small';
  } else if (eventKind === 'agent_call_start') {
    text = ev.prompt_preview || '';
  } else if (eventKind === 'agent_call_end') {
    text = (ev.ok ? 'done' : 'failed') + (ev.detail ? ' — ' + ev.detail : '');
  } else if (eventKind === 'transition') {
    text = ev.from_state + ' → ' + ev.to_state + ' (' + ev.by + ')';
  } else if (eventKind === 'story_published' || eventKind === 'publish') {
    text = '📰 PUBLISHED → ' + (ev.url || ev.path || '');
  } else if (eventKind === 'story_blocked') {
    text = '🚫 QA blocked';
  } else if (eventKind === 'research_pitches') {
    text = ev.count + ' pitches from beat=' + (ev.beat || '?');
  } else if (eventKind === 'commission_complete') {
    text = 'selected=' + ev.selected + ' held=' + (ev.editor_held + (ev.prefilter_held||0));
  } else if (eventKind === 'image_candidates') {
    text = ev.count + ' candidates for "' + (ev.query || '') + '"';
  } else if (eventKind === 'story_commissioned') {
    text = 'commissioned ' + (ev.section || '') + ' / ' + (ev.format || '');
  } else if (eventKind === 'fact_queries_unresolved') {
    text = 'writer left open: ' + (ev.queries || []).join(' · ');
  } else if (eventKind === 'edition_start') {
    text = 'beats=' + (ev.beats || []).join(',') + ' window=' + ev.time_window + (ev.dry_run ? ' (dry-run)' : '');
  } else if (eventKind === 'edition_end') {
    text = 'edition end — published ' + (ev.published || 0);
  } else {
    text = JSON.stringify({...ev, at: undefined, edition_id: undefined, event: undefined, agent: undefined});
  }

  const kindSpan = document.createElement('span');
  kindSpan.className = 'kind'; kindSpan.textContent = eventKind;
  d.appendChild(kindSpan);
  d.appendChild(document.createTextNode(' '));
  const textNode = document.createElement('span');
  textNode.textContent = text;
  d.appendChild(textNode);

  if (ev.story_id) {
    const m = document.createElement('div');
    m.className = 'meta'; m.textContent = 'story: ' + ev.story_id;
    d.appendChild(m);
  }

  row.appendChild(t); row.appendChild(a); row.appendChild(d);
  feed.appendChild(row);

  if (autoscroll.checked) window.scrollTo(0, document.body.scrollHeight);
}

showMessages.addEventListener('change', () => {
  document.querySelectorAll('.event.message').forEach(el => {
    el.classList.toggle('hidden', !showMessages.checked);
  });
});

// ---- control panel actions ----
const btnStart = document.getElementById('btn-start');
const btnStop = document.getElementById('btn-stop');
const btnUrl = document.getElementById('btn-url');
const btnLaunch = document.getElementById('btn-launch');
const urlInput = document.getElementById('story-url');
const runStatus = document.getElementById('run-status');

function setBusy(label) {
  runStatus.classList.add('busy');
  runStatus.textContent = label;
  btnStart.disabled = true;
  btnUrl.disabled = true;
  btnStop.disabled = false;
}
function setIdle(label) {
  runStatus.classList.remove('busy');
  runStatus.textContent = label || 'idle';
  btnStart.disabled = false;
  btnUrl.disabled = false;
  btnStop.disabled = true;
}

async function postJSON(path, body) {
  const r = await fetch(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(body || {}),
  });
  return { ok: r.ok, status: r.status, data: await r.json().catch(() => ({})) };
}

async function refreshStatus() {
  try {
    const r = await fetch('/api/status');
    const j = await r.json();
    if (j.orchestrator_running) setBusy('newsroom running…'); else setIdle('idle');
    btnLaunch.textContent = j.preview_running ? '🌐 Site running — open' : '🌐 Launch site';
  } catch (e) { /* server not up; ignore */ }
}

btnStart.addEventListener('click', async () => {
  setBusy('starting newsroom loop…');
  const res = await postJSON('/api/start', {});
  if (!res.ok) { setIdle('start failed: ' + (res.data.error || res.status)); return; }
  setBusy('looping all beats…');
});

btnStop.addEventListener('click', async () => {
  btnStop.disabled = true;
  runStatus.textContent = 'stopping…';
  const res = await postJSON('/api/stop', {});
  if (!res.ok) { runStatus.textContent = 'stop failed: ' + (res.data.error || res.status); btnStop.disabled = false; return; }
  setIdle('stopped');
});

btnUrl.addEventListener('click', async () => {
  const url = (urlInput.value || '').trim();
  if (!url || !/^https?:\/\//.test(url)) { urlInput.focus(); urlInput.style.borderColor = '#d86b4c'; return; }
  urlInput.style.borderColor = '';
  setBusy('fetching url + commissioning…');
  const res = await postJSON('/api/start-from-url', { url });
  if (!res.ok) { setIdle('start failed: ' + (res.data.error || res.status)); return; }
  setBusy('newsroom running on ' + url + '…');
});

btnLaunch.addEventListener('click', async () => {
  const res = await postJSON('/api/launch-site', {});
  if (res.ok && res.data.url) {
    btnLaunch.textContent = '🌐 Site running — open';
    window.open(res.data.url, '_blank', 'noopener');
  } else if (!res.ok) {
    runStatus.textContent = 'launch failed: ' + (res.data.error || res.status);
  }
});

setInterval(refreshStatus, 3000);
refreshStatus();

function connect() {
  const es = new EventSource('/events');
  es.onopen = () => { status.className = 'status live'; status.textContent = 'live · tailing ' + (window._logfile || 'latest'); };
  es.onmessage = (e) => {
    try { render(JSON.parse(e.data)); } catch (err) { console.warn('bad event', e.data, err); }
  };
  es.addEventListener('logfile', (e) => {
    window._logfile = e.data;
    status.textContent = 'live · tailing ' + e.data;
  });
  es.onerror = () => {
    status.className = 'status disconnected';
    status.textContent = 'disconnected · retrying…';
    es.close();
    setTimeout(connect, 1500);
  };
}
connect();
</script>
</body>
</html>
"""


def _latest_log(logs_dir: Path) -> Path | None:
    candidates = sorted(logs_dir.glob("edition-*.jsonl"), key=lambda p: p.stat().st_mtime)
    return candidates[-1] if candidates else None


_BACKLOG_MAX = 200  # cap initial dump so browser doesn't choke on huge logs


def _tail_lines(path: Path, poll: float = 0.4):
    """Yield each line as it's appended. If path rotates, reopen the new one.

    On first open, dumps only the last `_BACKLOG_MAX` non-`agent_message` lines
    plus the trailing few token deltas — agent_message events are token-level
    and would flood the browser if we dumped them all.
    """
    f = None
    last_opened: Path | None = None
    while True:
        current = path if path.exists() else None
        if current is None:
            latest = _latest_log(LOGS_DIR)
            if latest is not None:
                path = latest
                current = latest
            else:
                time.sleep(poll)
                continue
        if f is None or last_opened != current:
            if f is not None:
                f.close()
            f = current.open("r", encoding="utf-8", errors="replace")
            last_opened = current
            # Read whole file once to cap backlog. Filter out token-level
            # agent_message noise — only keep the last ~_BACKLOG_MAX of the
            # remaining structural events.
            all_lines = f.readlines()
            structural = [ln for ln in all_lines if '"agent_message"' not in ln]
            for ln in structural[-_BACKLOG_MAX:]:
                yield ln
            # f is already at EOF; subsequent readline() returns '' until appended
        line = f.readline()
        if line:
            yield line
        else:
            latest = _latest_log(LOGS_DIR)
            if latest is not None and latest != last_opened:
                path = latest
                continue
            time.sleep(poll)


_proc_lock = threading.Lock()
_PREVIEW_PORT = 4321


def _proc_alive(proc: subprocess.Popen | None) -> bool:
    return proc is not None and proc.poll() is None


class Handler(BaseHTTPRequestHandler):
    # shut up the default logs
    def log_message(self, format, *args): ...

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            return {}

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            body = HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/status":
            self._send_json(200, {
                "orchestrator_running": _proc_alive(getattr(self.server, "_orch_proc", None)),
                "preview_running": _proc_alive(getattr(self.server, "_preview_proc", None)),
                "preview_url": f"http://localhost:{_PREVIEW_PORT}",
            })
            return
        if self.path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self._stream_events()
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        if self.path == "/api/start":
            self._spawn_orchestrator(["--loop", "--max-per-beat", "1"])
            return
        if self.path == "/api/start-from-url":
            payload = self._read_json()
            url = (payload.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                self._send_json(400, {"error": "missing or invalid url"})
                return
            self._spawn_orchestrator(["--url", url])
            return
        if self.path == "/api/stop":
            self._stop_orchestrator()
            return
        if self.path == "/api/launch-site":
            self._spawn_preview()
            return
        self.send_response(404)
        self.end_headers()

    def _stop_orchestrator(self) -> None:
        with _proc_lock:
            proc = getattr(self.server, "_orch_proc", None)
            if not _proc_alive(proc):
                self._send_json(200, {"already_stopped": True})
                return
            try:
                # We started the subprocess with start_new_session=True, so kill the
                # whole process group to take down the orchestrator + any subprocs.
                os.killpg(os.getpgid(proc.pid), 15)  # SIGTERM
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(proc.pid), 9)  # SIGKILL
                except ProcessLookupError:
                    pass
            self._send_json(200, {"stopped": True, "pid": proc.pid})

    def _spawn_orchestrator(self, extra_args: list[str]) -> None:
        with _proc_lock:
            existing = getattr(self.server, "_orch_proc", None)
            if _proc_alive(existing):
                self._send_json(409, {"error": "newsroom already running", "pid": existing.pid})
                return
            cmd = [sys.executable, "-m", "newsroom", *extra_args]
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(ROOT),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError as e:
                self._send_json(500, {"error": f"spawn failed: {e}"})
                return
            self.server._orch_proc = proc  # type: ignore[attr-defined]
            self._send_json(202, {"started": True, "pid": proc.pid, "cmd": cmd})

    def _spawn_preview(self) -> None:
        with _proc_lock:
            existing = getattr(self.server, "_preview_proc", None)
            if _proc_alive(existing):
                self._send_json(200, {"already_running": True, "pid": existing.pid,
                                      "url": f"http://localhost:{_PREVIEW_PORT}"})
                return
            cmd = [sys.executable, "-m", "newsroom.preview", "--no-open", "--port", str(_PREVIEW_PORT)]
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(ROOT),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError as e:
                self._send_json(500, {"error": f"spawn failed: {e}"})
                return
            self.server._preview_proc = proc  # type: ignore[attr-defined]
            self._send_json(202, {"started": True, "pid": proc.pid,
                                  "url": f"http://localhost:{_PREVIEW_PORT}"})

    def _stream_events(self):
        log_path = getattr(self.server, "_log_path", None) or _latest_log(LOGS_DIR)
        if log_path is None:
            # Wait for one to appear
            log_path = LOGS_DIR / ".pending"
        try:
            self.wfile.write(f"event: logfile\ndata: {log_path.name}\n\n".encode())
            self.wfile.flush()
            for line in _tail_lines(log_path):
                line = line.strip()
                if not line:
                    continue
                try:
                    # Validate JSON to avoid client parse errors
                    json.loads(line)
                except json.JSONDecodeError:
                    continue
                self.wfile.write(f"data: {line}\n\n".encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return


def main() -> int:
    parser = argparse.ArgumentParser(description="Live newsroom UI")
    parser.add_argument("--port", type=int, default=4322)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--log", default=None, help="Specific JSONL to tail (default: newest edition-*.jsonl)")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server._log_path = Path(args.log).resolve() if args.log else None  # type: ignore[attr-defined]
    print(f"newsroom UI → http://{args.host}:{args.port}")
    print(f"tailing: {server._log_path or '(newest edition-*.jsonl in ' + str(LOGS_DIR) + ')'}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
