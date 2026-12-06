"""Entry point: `python -m brain [--text] [--trigger KIND] [--app NAME] [--no-body]`.

--text  one typed conversation (no voice minutes spent on audio), then exit.
default the full robot: Enter or the ESP32 button = talk, phone events on HTTP, briefings on schedule.
"""
from __future__ import annotations

import argparse
import sys
import threading
from datetime import datetime

import uvicorn

from brain.body import Body, FakeBody, make_body
from brain.config import Config, load_config
from brain.controller import Controller
from brain.events import create_app
from brain.scheduler import start_scheduler
from brain.triggers import Trigger
from brain.vault import Vault
from brain.voice import run_conversation

KINDS = ("talk", "morning", "evening", "app_open")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m brain", description="EMC Desk Companion brain")
    parser.add_argument("--text", action="store_true", help="one typed conversation, then exit")
    parser.add_argument("--trigger", choices=KINDS, default=None,
                        help="why the conversation starts (text mode default: talk; voice mode: start one right away)")
    parser.add_argument("--app", default="Instagram", help="app name for --trigger app_open (default: Instagram)")
    parser.add_argument("--no-body", action="store_true", help="use FakeBody even if BODY_PORT is set")
    return parser.parse_args(argv)


def _trigger(kind: str, app: str) -> Trigger:
    return Trigger("app_open", app) if kind == "app_open" else Trigger(kind)


KEYS = {"": "talk", "t": "talk", "m": "morning", "e": "evening", "i": "app_open"}
KEY_HELP = "Enter = talk, m = morning, e = evening, i = {app} opened"


def keyboard_trigger(line: str, app: str) -> Trigger | None:
    """What a typed line (then Enter) starts; None for unknown keys."""
    kind = KEYS.get(line.strip().lower())
    return _trigger(kind, app) if kind else None


def _run_text(cfg: Config, vault: Vault, body: Body, trigger: Trigger) -> None:
    if trigger.kind == "app_open":
        # Same as a real phone event: the open is logged first, so the counts match.
        vault.log_phone(trigger.app or "an app", datetime.now())
    run_conversation(cfg, vault, body, trigger, text_mode=True)


def _run_robot(cfg: Config, vault: Vault, body: Body, first: Trigger | None, app: str) -> None:
    ready = f"Ready. {KEY_HELP.format(app=app)}. Events on :{cfg.http_port}"
    stop = threading.Event()

    def runner(trigger: Trigger) -> None:
        print(f"[brain] starting conversation: {trigger}", flush=True)
        try:
            run_conversation(cfg, vault, body, trigger, live=controller.live)
        finally:
            print(ready, flush=True)

    controller = Controller(runner)
    server = uvicorn.Server(uvicorn.Config(create_app(vault, controller, cfg.event_cooldown_min),
                                           host="0.0.0.0", port=cfg.http_port))
    threading.Thread(target=server.run, name="events", daemon=True).start()
    start_scheduler(controller, cfg, stop)
    body.on_button(lambda: controller.submit(Trigger("talk")))

    def keyboard() -> None:
        for line in sys.stdin:
            trigger = keyboard_trigger(line, app)
            if trigger is None:
                print(f"[keys] unknown key {line.strip()!r}. {KEY_HELP.format(app=app)}", flush=True)
                continue
            if trigger.kind == "app_open":
                vault.log_phone(app, datetime.now())  # same as a real phone event, even mid-conversation
            controller.submit(trigger)

    threading.Thread(target=keyboard, name="keyboard", daemon=True).start()
    if first is not None:
        controller.submit(first)
    print(ready, flush=True)
    try:
        controller.run_forever(stop)
    except KeyboardInterrupt:
        print("\nBye.", flush=True)
    finally:
        stop.set()
        server.should_exit = True


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        cfg = load_config()
    except ValueError as exc:
        print(f"Config error: {exc}. See .env.example.", file=sys.stderr)
        return 2
    vault = Vault(cfg.vault_path)
    body = FakeBody() if args.no_body else make_body(cfg.body_port)
    try:
        if args.text:
            _run_text(cfg, vault, body, _trigger(args.trigger or "talk", args.app))
        else:
            first = _trigger(args.trigger, args.app) if args.trigger else None
            _run_robot(cfg, vault, body, first, args.app)
    finally:
        body.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
