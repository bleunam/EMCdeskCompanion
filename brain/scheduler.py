"""Morning/evening briefings: fire each once per day when its time has passed."""
import threading
from datetime import date, datetime, time

from brain.config import Config
from brain.controller import Controller
from brain.triggers import Trigger

CHECK_EVERY_S = 30


def due_briefings(now: datetime, times: dict[str, time], fired: dict[str, date]) -> list[str]:
    """Kinds whose time has passed today and that haven't fired today."""
    today = now.date()
    return [kind for kind, at in times.items() if now.time() >= at and fired.get(kind) != today]


def _tick(controller: Controller, times: dict[str, time], fired: dict[str, date], now: datetime) -> None:
    for kind in due_briefings(now, times, fired):
        # Only an accepted submit counts as fired; a busy robot retries on the next tick.
        if controller.submit(Trigger(kind)):
            fired[kind] = now.date()
            break  # one conversation at a time; any other due briefing goes next tick


def start_scheduler(controller: Controller, cfg: Config, stop: threading.Event) -> threading.Thread:
    times = {"morning": cfg.morning_time, "evening": cfg.evening_time}
    fired: dict[str, date] = {}

    def loop() -> None:
        while not stop.is_set():
            try:
                _tick(controller, times, fired, datetime.now())
            except Exception as exc:
                print(f"[scheduler] tick failed: {exc!r}")
            stop.wait(CHECK_EVERY_S)

    thread = threading.Thread(target=loop, name="scheduler", daemon=True)
    thread.start()
    return thread
