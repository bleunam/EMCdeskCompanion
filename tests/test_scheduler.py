import threading
from datetime import date, datetime, time

from brain.config import Config
from brain.scheduler import _tick, due_briefings, start_scheduler
from brain.triggers import Trigger

TIMES = {"morning": time(8, 30), "evening": time(20, 0)}
TODAY = date(2026, 12, 5)


def at(h, m):
    return datetime(2026, 12, 5, h, m)


def test_due_briefings():
    assert due_briefings(at(8, 29), TIMES, {}) == []
    assert due_briefings(at(8, 31), TIMES, {}) == ["morning"]
    assert due_briefings(at(8, 31), TIMES, {"morning": TODAY}) == []
    assert due_briefings(at(20, 5), TIMES, {"morning": TODAY}) == ["evening"]


def test_fired_yesterday_is_due_again():
    assert due_briefings(at(8, 31), TIMES, {"morning": date(2026, 12, 4)}) == ["morning"]


def test_exact_time_is_due():
    assert due_briefings(at(8, 30), TIMES, {}) == ["morning"]


class FakeController:
    def __init__(self, results):
        self.results = list(results)
        self.submitted = []

    def submit(self, trigger):
        self.submitted.append(trigger)
        return self.results.pop(0) if self.results else True


def test_tick_marks_fired_only_when_submit_accepted():
    fired = {}
    ctrl = FakeController([False, True])
    _tick(ctrl, TIMES, fired, at(8, 31))
    assert fired == {}
    _tick(ctrl, TIMES, fired, at(8, 32))
    assert fired == {"morning": TODAY}
    assert ctrl.submitted == [Trigger("morning"), Trigger("morning")]
    _tick(ctrl, TIMES, fired, at(8, 33))
    assert len(ctrl.submitted) == 2  # already fired today


def test_tick_submits_one_briefing_per_tick():
    fired = {}
    ctrl = FakeController([True])
    close = {"morning": time(8, 30), "evening": time(8, 32)}
    _tick(ctrl, close, fired, at(8, 33))  # both inside their window
    assert fired == {"morning": TODAY}
    assert ctrl.submitted == [Trigger("morning")]


def test_missed_briefing_is_skipped_not_fired_late():
    # Starting the robot at 11:00 must not open with the 08:30 morning briefing.
    assert due_briefings(at(8, 40), TIMES, {}) == []
    assert due_briefings(at(11, 0), TIMES, {}) == []
    assert due_briefings(at(21, 0), TIMES, {}) == []


def test_window_edge():
    assert due_briefings(at(8, 39), TIMES, {}) == ["morning"]
    assert due_briefings(at(8, 40), TIMES, {}) == []


def test_start_scheduler_runs_and_stops():
    ctrl = FakeController([True])
    just_now = (datetime.now() - __import__("datetime").timedelta(minutes=1)).time()
    cfg = Config("k", "a", __import__("pathlib").Path("/tmp/v"), None,
                 morning_time=just_now, evening_time=time(23, 59))
    stop = threading.Event()
    thread = start_scheduler(ctrl, cfg, stop)
    for _ in range(200):
        if ctrl.submitted:
            break
        threading.Event().wait(0.01)
    assert Trigger("morning") in ctrl.submitted
    stop.set()
    thread.join(2)
    assert not thread.is_alive()
