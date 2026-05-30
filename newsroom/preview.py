"""Preview command: runs `astro dev` in the site/ directory and opens a browser.

Usage:
    python -m newsroom.preview [--port 4321] [--no-open]
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(prog="newsroom.preview",
                                     description="Start the Astro dev server for the newspaper site.")
    parser.add_argument("--port", type=int, default=4321)
    parser.add_argument("--no-open", action="store_true", help="Don't open the browser automatically.")
    parser.add_argument("--build", action="store_true", help="Run a production build instead of dev server.")
    args = parser.parse_args()

    site_dir = Path(os.environ.get("NEWSROOM_SITE_DIR", ROOT / "site")).resolve()
    if not (site_dir / "package.json").exists():
        print(f"error: no package.json in {site_dir}", file=sys.stderr)
        return 2

    if args.build:
        print(f"→ astro build in {site_dir}")
        return subprocess.call(["npm", "run", "build"], cwd=site_dir)

    url = f"http://localhost:{args.port}"
    print(f"→ astro dev on {url} (ctrl-C to stop)")
    proc = subprocess.Popen(
        ["npm", "run", "dev", "--", "--port", str(args.port)],
        cwd=site_dir,
    )
    try:
        if not args.no_open:
            # Give dev server a moment to come up
            time.sleep(2.0)
            webbrowser.open(url)
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        try:
            return proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            return 130


if __name__ == "__main__":
    sys.exit(main())
