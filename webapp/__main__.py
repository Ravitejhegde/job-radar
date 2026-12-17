"""uv run python -m webapp [--port 8000] [--no-browser]

Starts the Job Radar web app on http://127.0.0.1:8000 and opens it in your browser.
If it is already running, it just opens the browser. Only your own PC can reach it.
Stop it by closing its window (or Ctrl+C).
"""

from __future__ import annotations

import argparse
import os
import threading
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _running(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "/api/meta", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def main() -> None:
    ap = argparse.ArgumentParser(prog="webapp")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    os.chdir(ROOT)  # the desktop icon may start us from anywhere
    url = f"http://127.0.0.1:{args.port}"
    if _running(url):
        print(f"Job Radar is already running: opening {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return
    import uvicorn

    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"Job Radar is running at {url}")
    print("Keep this window open while you use the app. Close it to stop Job Radar.")
    uvicorn.run("webapp.api:app", host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
