"""Half-duplex audio: the laptop mic is the only mic, so mute it while the robot speaks.

The SDK has no "agent finished speaking" event, so we estimate it: every chunk of agent audio
extends a deadline by its playback length (16 kHz, 16-bit mono = 32 000 bytes/s), plus a short tail
for the speaker/room. While `now < deadline + tail`, the mic callback gets silence instead of audio.
"""
import threading
import time
from collections.abc import Callable

from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

POLL_S = 0.1
_NEVER = float("-inf")  # no audio played yet: never muted


class MuteClock:
    def __init__(self, tail_s: float = 0.4, bytes_per_s: int = 32000) -> None:
        self.tail_s = tail_s
        self.bytes_per_s = bytes_per_s
        self._deadline = _NEVER
        self._lock = threading.Lock()

    def extend(self, nbytes: int, now: float) -> None:
        with self._lock:
            self._deadline = max(self._deadline, now) + nbytes / self.bytes_per_s

    def muted(self, now: float) -> bool:
        with self._lock:
            return now < self._deadline + self.tail_s

    def reset(self) -> None:
        with self._lock:
            self._deadline = _NEVER


class HalfDuplexAudio(DefaultAudioInterface):
    def __init__(
        self,
        on_speaking_change: Callable[[bool], None] | None = None,
        clock: MuteClock | None = None,
    ) -> None:
        super().__init__()
        self._on_speaking_change = on_speaking_change
        self._clock = clock or MuteClock()
        self._speaking = False
        self._watch_stop = threading.Event()
        self._watcher: threading.Thread | None = None

    def start(self, input_callback: Callable[[bytes], None]) -> None:
        def gated(chunk: bytes) -> None:
            if self._clock.muted(time.monotonic()):
                chunk = b"\x00" * len(chunk)
            input_callback(chunk)

        self._stop_watcher()
        self._clock.reset()
        self._speaking = False
        super().start(gated)
        self._watch_stop = threading.Event()
        self._watcher = threading.Thread(target=self._watch, args=(self._watch_stop,), daemon=True)
        self._watcher.start()

    def stop(self) -> None:
        self._stop_watcher()
        super().stop()
        self._set_speaking(False)

    def output(self, audio: bytes) -> None:
        self._clock.extend(len(audio), time.monotonic())
        super().output(audio)

    def interrupt(self) -> None:
        self._clock.reset()
        super().interrupt()

    def _stop_watcher(self) -> None:
        self._watch_stop.set()
        watcher, self._watcher = self._watcher, None
        if watcher and watcher is not threading.current_thread():
            watcher.join(timeout=1.0)

    def _watch(self, stop: threading.Event) -> None:
        while not stop.wait(POLL_S):
            self._set_speaking(self._clock.muted(time.monotonic()))

    def _set_speaking(self, speaking: bool) -> None:
        if speaking == self._speaking:
            return
        self._speaking = speaking
        if self._on_speaking_change:
            try:
                self._on_speaking_change(speaking)
            except Exception as exc:
                print(f"[audio] speaking-change callback failed: {exc}")
