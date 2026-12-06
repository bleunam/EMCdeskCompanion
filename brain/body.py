"""The robot's body: an ESP32 on USB serial, or a FakeBody that just prints.

Serial protocol (115200 baud, one ASCII line per message):
  laptop -> ESP32: `FACE <mood>`, `MOVE <gesture>`, `TALK 1|0` (talking bounce on top of the mood;
                   any FACE line turns it off, except `FACE talking`)
  ESP32 -> laptop: `READY` on boot, `BTN` when the button is pressed
"""
import threading
import time
from collections.abc import Callable
from typing import Protocol

import serial

MOODS = ("neutral", "happy", "angry", "sad", "tired", "listening", "thinking", "talking")
GESTURES = ("wave", "nod", "shake", "flex", "rest")


class Body(Protocol):
    def face(self, mood: str) -> None: ...
    def move(self, gesture: str) -> None: ...
    def talk(self, on: bool) -> None: ...
    def on_button(self, cb: Callable[[], None]) -> None: ...
    def close(self) -> None: ...


def _face_line(mood: str) -> str:
    return f"FACE {mood if mood in MOODS else 'neutral'}"


def _move_line(gesture: str) -> str | None:
    return f"MOVE {gesture}" if gesture in GESTURES else None


class FakeBody:
    """No hardware: records and prints the commands the ESP32 would get."""

    def __init__(self) -> None:
        self.log: list[str] = []
        self._button_cb: Callable[[], None] | None = None

    def _send(self, line: str) -> None:
        self.log.append(line)
        print(f"[body] {line}")

    def face(self, mood: str) -> None:
        self._send(_face_line(mood))

    def move(self, gesture: str) -> None:
        line = _move_line(gesture)
        if line:
            self._send(line)

    def talk(self, on: bool) -> None:
        self._send(f"TALK {1 if on else 0}")

    def check(self, timeout_s: float = 1.5) -> str | None:
        """PING the board; None when it answers READY, else what went wrong (for a warning).

        Catches a board running another sketch (e.g. the servo test), which silently ignores
        every FACE/MOVE/TALK line (2026-12-06)."""
        self._send("PING")
        heard = b""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                raw = self._serial.readline()
            except Exception as exc:
                return f"could not read from the board ({exc})"
            if raw.strip() == b"READY":
                return None
            if raw.strip():
                heard = raw.strip()
        if heard:
            return f"it answered {heard.decode('ascii', 'replace')[:60]!r} instead of READY: another sketch is flashed"
        return "no answer to PING: is it booted, with firmware/esp32_body flashed?"

    def on_button(self, cb: Callable[[], None]) -> None:
        self._button_cb = cb

    def close(self) -> None:
        pass


class SerialBody:
    def __init__(self, port: str, baud: int = 115200, serial_factory=serial.Serial) -> None:
        self._serial = serial_factory(port, baud, timeout=0.2)
        self._button_cb: Callable[[], None] | None = None
        self._write_lock = threading.Lock()
        self._stop = threading.Event()
        self._reader: threading.Thread | None = None

    def _send(self, line: str) -> None:
        try:
            with self._write_lock:
                self._serial.write(f"{line}\n".encode("ascii"))
        except Exception as exc:  # unplugged mid-run: keep talking
            print(f"[body] serial write failed ({exc}); continuing without the body")

    def face(self, mood: str) -> None:
        self._send(_face_line(mood))

    def move(self, gesture: str) -> None:
        line = _move_line(gesture)
        if line:
            self._send(line)

    def talk(self, on: bool) -> None:
        self._send(f"TALK {1 if on else 0}")

    def check(self, timeout_s: float = 1.5) -> str | None:
        """PING the board; None when it answers READY, else what went wrong (for a warning).

        Catches a board running another sketch (e.g. the servo test), which silently ignores
        every FACE/MOVE/TALK line (2026-12-06)."""
        self._send("PING")
        heard = b""
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                raw = self._serial.readline()
            except Exception as exc:
                return f"could not read from the board ({exc})"
            if raw.strip() == b"READY":
                return None
            if raw.strip():
                heard = raw.strip()
        if heard:
            return f"it answered {heard.decode('ascii', 'replace')[:60]!r} instead of READY: another sketch is flashed"
        return "no answer to PING: is it booted, with firmware/esp32_body flashed?"

    def on_button(self, cb: Callable[[], None]) -> None:
        # The reader starts with the first callback so no BTN line is read before someone listens.
        self._button_cb = cb
        if self._reader is None:
            self._reader = threading.Thread(target=self._read_loop, daemon=True)
            self._reader.start()

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                raw = self._serial.readline()
            except Exception as exc:
                if not self._stop.is_set():
                    print(f"[body] serial read failed ({exc}); button disabled")
                return
            if raw.strip() == b"BTN":
                cb = self._button_cb
                if cb:
                    try:
                        cb()
                    except Exception as exc:
                        print(f"[body] button callback failed: {exc}")

    def close(self) -> None:
        self._stop.set()
        try:
            self._serial.close()
        except Exception:
            pass


def make_body(port: str | None) -> Body:
    """SerialBody on `port`; FakeBody when there is no port or it can't be opened."""
    if not port:
        return FakeBody()
    try:
        body = SerialBody(port)
    except Exception as exc:
        print(f"[body] could not open {port} ({exc}); using FakeBody")
        return FakeBody()
    problem = body.check()
    if problem:
        print(f"[body] WARNING {port}: {problem}. Flash firmware/esp32_body, or the face and arms won't move.")
    else:
        print(f"[body] ESP32 ready on {port}")
    return body
