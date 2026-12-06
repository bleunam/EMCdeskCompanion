from array import array

from brain.audio import HalfDuplexAudio, MuteClock, rms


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


def _pcm(amplitude: int, n: int = 4000) -> bytes:
    return array("h", [amplitude if i % 2 else -amplitude for i in range(n)]).tobytes()


def test_rms_of_silence_and_square_wave():
    assert rms(b"") == 0.0
    assert rms(_pcm(0)) == 0.0
    assert rms(_pcm(1000)) == 1000.0


def test_loud_unmuted_chunk_reports_voice():
    heard, sent = [], []
    a = HalfDuplexAudio(on_voice=heard.append, voice_rms=300)
    a._input_callback = sent.append
    a._gated(_pcm(50))      # room noise
    a._gated(_pcm(1200))    # someone talking
    assert heard == [1200.0]
    assert sent == [b"\x00" * 8000, _pcm(1200)]


def test_muted_chunk_never_counts_as_voice():
    heard, sent = [], []
    clock = MuteClock()
    a = HalfDuplexAudio(on_voice=heard.append, clock=clock, voice_rms=300)
    a._input_callback = sent.append
    clock.extend(32000, now=time.monotonic())  # the robot is talking
    a._gated(_pcm(5000))
    assert heard == []
    assert sent == [b"\x00" * 8000]


def test_voice_threshold_from_env(monkeypatch):
    monkeypatch.setenv("VOICE_RMS", "800")
    assert HalfDuplexAudio().voice_rms == 800.0


def _gate(voice_rms=150):
    sent = []
    a = HalfDuplexAudio(voice_rms=voice_rms)
    a._input_callback = sent.append
    t = [100.0]
    a._now = lambda: t[0]
    return a, sent, t


def test_room_chatter_becomes_silence():
    a, sent, _ = _gate()
    a._gated(_pcm(120))     # chatter across the room (recordings: 30-150)
    assert sent == [b"\x00" * 8000]


def test_pause_between_words_goes_through():
    a, sent, t = _gate()
    a._gated(_pcm(400))     # the user (recordings: 200-500)
    t[0] += 0.5
    a._gated(_pcm(90))      # short pause: still inside GATE_HOLD_S
    t[0] += 0.5
    a._gated(_pcm(90))      # pause over: silence, so the server can close the turn
    assert sent == [_pcm(400), _pcm(90), b"\x00" * 8000]


def test_gate_off_with_zero():
    a, sent, _ = _gate(voice_rms=0)
    a._gated(_pcm(20))
    assert sent == [_pcm(20)]
