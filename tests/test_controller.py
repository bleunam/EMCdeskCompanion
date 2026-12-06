import threading
import time

from brain.controller import Controller
from brain.triggers import Trigger


def wait_until(predicate, timeout=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.005)
    return predicate()


def start(controller):
    stop = threading.Event()
    thread = threading.Thread(target=controller.run_forever, args=(stop,), daemon=True)
    thread.start()
    return stop, thread


def test_runs_submitted_trigger():
    ran = []
    c = Controller(ran.append)
    stop, thread = start(c)
    assert c.submit(Trigger("talk")) is True
    assert wait_until(lambda: ran == [Trigger("talk")])
    assert wait_until(lambda: not c.busy)
    stop.set()
    thread.join(1)
    assert not thread.is_alive()


def test_submit_while_busy_is_dropped(capsys):
    release, started, ran = threading.Event(), threading.Event(), []

    def runner(t):
        started.set()
        release.wait(2)
        ran.append(t)

    c = Controller(runner)
    stop, thread = start(c)
    assert c.submit(Trigger("talk")) is True
    assert started.wait(1)
    assert c.busy
    assert c.submit(Trigger("app_open", "TikTok")) is False
    assert "busy, dropped" in capsys.readouterr().out
    release.set()
    assert wait_until(lambda: ran == [Trigger("talk")] and not c.busy)
    assert c.submit(Trigger("evening")) is True  # free again
    stop.set()
    thread.join(1)


def test_second_submit_before_loop_picks_up_first_is_dropped():
    c = Controller(lambda t: None)  # loop not running yet
    assert c.submit(Trigger("talk")) is True
    assert c.busy
    assert c.submit(Trigger("morning")) is False


def test_runner_exception_does_not_kill_loop(capsys):
    calls = []

    def runner(t):
        calls.append(t)
        if len(calls) == 1:
            raise RuntimeError("boom")

    c = Controller(runner)
    stop, thread = start(c)
    c.submit(Trigger("talk"))
    assert wait_until(lambda: len(calls) == 1 and not c.busy)
    assert "boom" in capsys.readouterr().out
    assert c.submit(Trigger("morning")) is True
    assert wait_until(lambda: len(calls) == 2)
    stop.set()
    thread.join(1)


def test_stop_ends_loop_when_idle():
    c = Controller(lambda t: None)
    stop, thread = start(c)
    stop.set()
    thread.join(1)
    assert not thread.is_alive()


# --- a phone event during a conversation goes to that conversation instead of being dropped ---

def test_phone_event_while_busy_goes_to_running_conversation():
    seen = []
    c = Controller(lambda t: None)
    c._running = True                      # a conversation is on
    c.live.attach(seen.append)
    assert c.submit(Trigger("app_open", "Instagram")) is True
    assert seen == [Trigger("app_open", "Instagram")]
    assert c.submit(Trigger("talk")) is False  # only phone events are passed on
    assert seen == [Trigger("app_open", "Instagram")]


def test_phone_event_while_busy_without_listener_is_dropped():
    c = Controller(lambda t: None)
    c._running = True
    assert c.submit(Trigger("app_open", "Instagram")) is False
    c.live.attach(lambda t: None)
    c.live.detach()
    assert c.submit(Trigger("app_open", "Instagram")) is False


def test_failing_listener_counts_as_dropped():
    c = Controller(lambda t: None)
    c._running = True
    c.live.attach(lambda t: 1 / 0)
    assert c.submit(Trigger("app_open", "Instagram")) is False
