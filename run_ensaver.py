"""One-click launcher for the Ensaver E-Summit prototype."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import webbrowser

# Ensure imports work regardless of working directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.server import run_server


def main() -> None:
    env_port = os.environ.get("PORT")
    is_cloud = bool(env_port or os.environ.get("RENDER"))
    default_host = "0.0.0.0" if is_cloud else "127.0.0.1"
    default_port = int(env_port) if env_port else 8765

    parser = argparse.ArgumentParser(description="Run the Ensaver working prototype server.")
    parser.add_argument("--host", default=default_host, help=f"Host interface (default: {default_host})")
    parser.add_argument("--port", type=int, default=default_port, help=f"Port number (default: {default_port})")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    server = run_server(host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}"

    print("=" * 60)
    print("  ENSAVER — Energy & Carbon Intelligence Prototype")
    print(f"  Dashboard URL : {url}")
    print("  Products      : Ensaver Sites (Buildings) + Ensaver Compute (Cloud)")
    print("  Press Ctrl+C to stop the server.")
    print("=" * 60)

    if not args.no_browser and not is_cloud:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Ensaver server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
