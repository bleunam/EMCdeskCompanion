from brain.audio import MuteClock


def test_not_muted_initially():
    assert not MuteClock().muted(0.0)
    assert not MuteClock().muted(123.4)


def test_one_second_of_audio_mutes_for_1_4s():
    clock = MuteClock()
    clock.extend(32000, now=0)
    assert clock.muted(1.3)
    assert not clock.muted(1.5)


def test_back_to_back_chunks_accumulate():
    clock = MuteClock()
    clock.extend(16000, now=0)
    clock.extend(16000, now=0)
    assert clock.muted(1.3)
    assert not clock.muted(1.5)


def test_gap_restarts_from_now():
    clock = MuteClock()
    clock.extend(32000, now=0)
    clock.extend(32000, now=10)
    assert clock.muted(10.9)
    assert not clock.muted(11.5)


def test_reset_unmutes():
    clock = MuteClock()
    clock.extend(32000, now=0)
    clock.reset()
    assert not clock.muted(0.5)


def test_playing_for_counts_down_queued_audio():
    clock = MuteClock()
    assert clock.playing_for(0.0) == 0.0
    clock.extend(32000, now=0)
    assert clock.playing_for(0.25) == 0.75
    assert clock.playing_for(5.0) == 0.0


# --- HalfDuplexAudio stop (hang-up deadlock, voice test 2026-12-05) ---
import threading
import time

from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface

from brain.audio import HalfDuplexAudio


def test_stop_from_mic_callback_does_not_block(monkeypatch):
    """The SDK can call stop() inside the mic callback; that call must return at once."""
    release = threading.Event()
    stopped = threading.Event()

    def blocking_stop(self):  # stands in for PortAudio waiting on the running callback
        release.wait(5)
        stopped.set()

    monkeypatch.setattr(DefaultAudioInterface, "stop", blocking_stop)
    audio = HalfDuplexAudio()
    audio._input_callback = lambda chunk: audio.stop()  # send fails -> SDK ends the session

    t0 = time.monotonic()
    audio._gated(b"\x01\x02")
    assert time.monotonic() - t0 < 0.5
    release.set()
    assert stopped.wait(2)  # the real stop still happens, on a helper thread


def test_stop_waits_for_queued_speech(monkeypatch):
    monkeypatch.setattr(DefaultAudioInterface, "stop", lambda self: None)
    clock = MuteClock(tail_s=0)
    audio = HalfDuplexAudio(clock=clock)
    clock.extend(6400, now=time.monotonic())  # 0.2 s of speech still queued
    t0 = time.monotonic()
    audio.stop()
    assert time.monotonic() - t0 >= 0.15


def test_stop_drain_is_capped(monkeypatch):
    monkeypatch.setattr(DefaultAudioInterface, "stop", lambda self: None)
    clock = MuteClock(tail_s=0)
    audio = HalfDuplexAudio(clock=clock)
    audio.drain_max_s = 0.2
    clock.extend(32000 * 60, now=time.monotonic())  # a minute queued
    t0 = time.monotonic()
    audio.stop()
    assert time.monotonic() - t0 < 1.0


def test_muted_mic_sends_silence(monkeypatch):
    clock = MuteClock()
    audio = HalfDuplexAudio(clock=clock)
    sent = []
    audio._input_callback = sent.append
    audio._gated(b"\x05\x05")
    clock.extend(32000, now=time.monotonic())
    audio._gated(b"\x05\x05")
    assert sent == [b"\x05\x05", b"\x00\x00"]
