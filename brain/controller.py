"""One conversation at a time. Triggers that arrive while busy are dropped, not queued.

Except a phone event during a conversation: it goes to the running conversation (`live`), so the
robot calls it out right there. Dropping it made the robot ignore Instagram opens (voice test 2026-12-06).
"""
import threading
from collections.abc import Callable

from brain.triggers import Trigger


class LiveEvents:
    """Where a running conversation listens for phone events (attach/detach around the call)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._handler: Callable[[Trigger], None] | None = None

    def attach(self, handler: Callable[[Trigger], None]) -> None:
        with self._lock:
            self._handler = handler

    def detach(self) -> None:
        with self._lock:
            self._handler = None

    def deliver(self, trigger: Trigger) -> bool:
        with self._lock:
            handler = self._handler
        if handler is None:
            return False
        try:
            handler(trigger)
        except Exception as exc:
            print(f"[controller] could not pass {trigger} to the conversation: {exc!r}")
            return False
        return True


class Controller:
    def __init__(self, runner: Callable[[Trigger], None]) -> None:
        self.live = LiveEvents()
        self._runner = runner
        self._cond = threading.Condition()
        self._pending: Trigger | None = None
        self._running = False

    @property
    def busy(self) -> bool:
        """True while a conversation is running or one is waiting to start."""
        with self._cond:
            return self._running or self._pending is not None

    def submit(self, trigger: Trigger) -> bool:
        with self._cond:
            busy = self._running or self._pending is not None
            if not busy:
                self._pending = trigger
                self._cond.notify_all()
                return True
        if trigger.kind == "app_open" and self.live.deliver(trigger):
            print(f"[controller] passed {trigger} to the running conversation")
            return True
        print(f"[controller] busy, dropped {trigger}")
        return False

    def run_forever(self, stop: threading.Event) -> None:
        while not stop.is_set():
            with self._cond:
                if self._pending is None:
                    self._cond.wait(timeout=0.2)
                if self._pending is None:
                    continue
                trigger, self._pending = self._pending, None
                self._running = True
            try:
                self._runner(trigger)
            except Exception as exc:
                print(f"[controller] conversation failed: {exc!r}")
            finally:
                with self._cond:
                    self._running = False
