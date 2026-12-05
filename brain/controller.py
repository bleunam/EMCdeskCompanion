"""One conversation at a time. Triggers that arrive while busy are dropped, not queued."""
import threading
from collections.abc import Callable

from brain.triggers import Trigger


class Controller:
    def __init__(self, runner: Callable[[Trigger], None]) -> None:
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
            if self._running or self._pending is not None:
                print(f"[controller] busy, dropped {trigger}")
                return False
            self._pending = trigger
            self._cond.notify_all()
            return True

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
