"""Start the Smart Racing Championship web frontend backed by the game engine.

Usage:  python run_web.py [--port 8000] [--no-browser]
Then open the address it prints (8000, or the next free port if 8000 is busy).
"""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from smart_racing.web.server import make_server  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Smart Racing Championship web server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    # If the port is taken (e.g. Docker Desktop often holds 8000) or reserved
    # by Windows, try the next ports instead of failing.
    server, port = None, args.port
    for port in range(args.port, args.port + 20):
        try:
            server = make_server(args.host, port)
            break
        except OSError:
            print(f"Port {port} is in use or not allowed, trying {port + 1}...", flush=True)
    if server is None:
        raise SystemExit(f"No free port between {args.port} and {args.port + 19}; try --port 5050")
    url = f"http://{args.host}:{port}/"
    print(f"Smart Racing Championship web app running at {url}  (Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
