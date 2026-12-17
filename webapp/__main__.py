"""uv run python -m webapp [--port 8000] [--no-browser]

Starts the Job Radar web app on http://127.0.0.1:8000 and opens it in your browser.
Only your own PC can reach it (127.0.0.1). Stop it with Ctrl+C.
"""

from __future__ import annotations

import argparse
import threading
import webbrowser


def main() -> None:
    ap = argparse.ArgumentParser(prog="webapp")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()
    import uvicorn

    url = f"http://127.0.0.1:{args.port}"
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    print(f"Job Radar is running at {url}  (press Ctrl+C to stop)")
    uvicorn.run("webapp.api:app", host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
