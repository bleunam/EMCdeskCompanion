"""Send one fake "app opened" event to the brain's event server (a stand-in for the iPhone).

Usage:
    python scripts/fake_events.py                         # Instagram on localhost:8765
    python scripts/fake_events.py Instagram --host 192.168.1.20:8765
"""
from __future__ import annotations

import argparse
import json
import sys

import httpx


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("app", nargs="?", default="Instagram", help="app name (default: Instagram)")
    parser.add_argument("--host", default="localhost:8765", help="host:port of the brain (default: localhost:8765)")
    args = parser.parse_args(argv)

    url = f"http://{args.host}/event"
    try:
        response = httpx.post(url, json={"type": "app_open", "app": args.app}, timeout=5)
    except httpx.HTTPError as exc:
        print(f"Could not reach {url}: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(response.json() if response.headers.get("content-type", "").startswith("application/json") else response.text))
    return 0 if response.is_success else 1


if __name__ == "__main__":
    sys.exit(main())
