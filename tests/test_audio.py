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
