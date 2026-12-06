"""Half-duplex audio: the laptop mic is the only mic, so mute it while the robot speaks.

The SDK has no "agent finished speaking" event, so we estimate it: every chunk of agent audio
extends a deadline by its playback length (16 kHz, 16-bit mono = 32 000 bytes/s), plus a short tail
for the speaker/room. While `now < deadline + tail`, the mic callback gets silence instead of audio.

Hang-up (voice test 2026-12-05): when the server closes the socket after `end_call`, the SDK may
notice it inside the mic callback (its next send fails) and call `stop()` from PortAudio's own
callback thread. Stopping the stream there waits for that same callback: a deadlock, the brain never
hears the disconnect and the user has to Ctrl+C. So a stop from the callback thread runs on a helper
thread, and every stop first lets the queued speech play out (the goodbye isn't cut off).

Voices in the room (voice tests 2026-12-06): the server transcribes quiet chatter across the room as
more of the user's turn, so the turn never ends, no reply comes, and the silence fallback hung up.
In the recordings the user's voice reached about 200-500 RMS and the room 30-150. So the mic is
gated: a chunk below `voice_rms` is sent as silence, unless a loud chunk came less than
`GATE_HOLD_S` ago (pauses between words go through). Loud chunks are also reported (`on_voice`),
which keeps the call open while someone talks. VOICE_RMS=0 turns the gate off.
"""
import math
import os
import threading
import time
from array import array
from collections.abc import Callable

from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

POLL_S = 0.1
DRAIN_MAX_S = 8.0  # longest we wait for queued speech to finish before stopping
# Mic level (RMS of 16-bit samples) that counts as the user talking: below it the mic sends silence.
# Tune with VOICE_RMS in .env (the hold message prints the level); 0 turns the gate off.
VOICE_RMS = 150.0
GATE_HOLD_S = 0.75  # after a loud chunk, keep the gate open this long (pauses between words)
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

    def playing_for(self, now: float) -> float:
        """Seconds of queued agent audio still to play (0 when nothing is playing)."""
        with self._lock:
            return max(0.0, self._deadline - now)


def rms(chunk: bytes) -> float:
    """Loudness of a chunk of 16-bit little-endian mono PCM (0 for silence, 32767 at full scale)."""
    samples = array("h", chunk[: len(chunk) - len(chunk) % 2])
    if not samples:
        return 0.0
    return math.sqrt(sum(x * x for x in samples) / len(samples))


class HalfDuplexAudio(DefaultAudioInterface):
    def __init__(
        self,
        on_speaking_change: Callable[[bool], None] | None = None,
        clock: MuteClock | None = None,
        on_voice: Callable[[float], None] | None = None,
        voice_rms: float | None = None,
    ) -> None:
        super().__init__()
        self._on_speaking_change = on_speaking_change
        self._on_voice = on_voice
        self.voice_rms = voice_rms if voice_rms is not None else float(os.environ.get("VOICE_RMS", VOICE_RMS))
        self._gate_open_until = float("-inf")
        self._now = time.monotonic
        self._clock = clock or MuteClock()
        self._speaking = False
        self._watch_stop = threading.Event()
        self._watcher: threading.Thread | None = None
        self._input_callback: Callable[[bytes], None] | None = None
        self._in_mic_callback = threading.local()
        self.drain_max_s = DRAIN_MAX_S

    def start(self, input_callback: Callable[[bytes], None]) -> None:
        self._stop_watcher()
        self._clock.reset()
        self._speaking = False
        self._input_callback = input_callback
        super().start(self._gated)
        self._watch_stop = threading.Event()
        self._watcher = threading.Thread(target=self._watch, args=(self._watch_stop,), daemon=True)
        self._watcher.start()

    def _gated(self, chunk: bytes) -> None:
        now = self._now()
        if self._clock.muted(now):
            chunk = b"\x00" * len(chunk)
        elif self.voice_rms > 0:
            level = rms(chunk)
            if level >= self.voice_rms:
                self._gate_open_until = now + GATE_HOLD_S
                if self._on_voice is not None:
                    try:
                        self._on_voice(level)
                    except Exception as exc:
                        print(f"[audio] voice callback failed: {exc}")
            elif now >= self._gate_open_until:
                chunk = b"\x00" * len(chunk)  # room noise, not the user
        self._in_mic_callback.active = True
        try:
            if self._input_callback is not None:
                self._input_callback(chunk)
        finally:
            self._in_mic_callback.active = False

    def stop(self) -> None:
        if getattr(self._in_mic_callback, "active", False):
            # Called from PortAudio's callback thread: stopping here would deadlock.
            threading.Thread(target=self._stop_now, name="audio-stop", daemon=True).start()
            return
        self._stop_now()

    def _stop_now(self) -> None:
        self._drain()
        self._stop_watcher()
        super().stop()
        self._set_speaking(False)

    def _drain(self) -> None:
        """Let the speech already queued (the goodbye) finish playing, at most drain_max_s."""
        deadline = time.monotonic() + self.drain_max_s
        while True:
            now = time.monotonic()
            left = self._clock.playing_for(now)
            if left <= 0 or now >= deadline:
                return
            time.sleep(min(left, deadline - now, POLL_S))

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
