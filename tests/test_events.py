from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from brain.events import create_app
from brain.triggers import Trigger
from brain.vault import Vault

T0 = datetime(2026, 12, 5, 10, 3)


class FakeController:
    def __init__(self, accept=True):
        self.accept = accept
        self.submitted: list[Trigger] = []

    def submit(self, trigger):
        self.submitted.append(trigger)
        return self.accept


class Clock:
    def __init__(self, now=T0):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path)


def client_for(vault, controller, cooldown_min=10, clock=None):
    return TestClient(create_app(vault, controller, cooldown_min, clock or Clock()))


def tiktok(client):
    return client.post("/event", json={"type": "app_open", "app": "TikTok"})


def test_event_logs_and_triggers(vault):
    ctrl = FakeController()
    r = tiktok(client_for(vault, ctrl))
    assert r.status_code == 200
    assert r.json() == {"logged": True, "count": 1, "triggered": True}
    assert ctrl.submitted == [Trigger("app_open", "TikTok")]
    assert "- 10:03 Opened TikTok" in vault.read_daily(T0.date())


def test_event_cooldown(vault):
    ctrl, clock = FakeController(), Clock()
    client = client_for(vault, ctrl, cooldown_min=10, clock=clock)
    assert tiktok(client).json()["triggered"] is True
    clock.now = T0 + timedelta(minutes=2)
    second = tiktok(client).json()
    assert second == {"logged": True, "count": 2, "triggered": False}
    assert len(ctrl.submitted) == 1
    clock.now = T0 + timedelta(minutes=11)
    assert tiktok(client).json()["triggered"] is True
    assert len(ctrl.submitted) == 2


def test_event_cooldown_zero_triggers_every_time(vault):
    ctrl, clock = FakeController(), Clock()
    client = client_for(vault, ctrl, cooldown_min=0, clock=clock)
    assert tiktok(client).json()["triggered"] is True
    clock.now = T0 + timedelta(minutes=2)
    assert tiktok(client).json()["triggered"] is True
    assert len(ctrl.submitted) == 2


def test_event_logged_even_when_busy(vault):
    ctrl = FakeController(accept=False)
    r = tiktok(client_for(vault, ctrl))
    assert r.status_code == 200
    assert r.json() == {"logged": True, "count": 1, "triggered": False}
    assert vault.phone_opens(T0.date(), "TikTok") == 1


def test_busy_event_does_not_start_cooldown(vault):
    ctrl, clock = FakeController(accept=False), Clock()
    client = client_for(vault, ctrl, clock=clock)
    tiktok(client)
    ctrl.accept = True
    clock.now = T0 + timedelta(minutes=1)
    assert tiktok(client).json()["triggered"] is True


def test_bad_event_body_is_422(vault):
    client = client_for(vault, FakeController())
    assert client.post("/event", json={"type": "app_open"}).status_code == 422
    assert client.post("/event", json={"app": "TikTok", "type": "nope"}).status_code == 422
    assert client.post("/event", content="not json").status_code == 422


def test_manual_trigger(vault):
    ctrl = FakeController()
    client = client_for(vault, ctrl)
    for kind in ("morning", "evening", "talk"):
        r = client.post(f"/trigger/{kind}")
        assert r.status_code == 200
        assert r.json() == {"triggered": True}
    assert ctrl.submitted == [Trigger("morning"), Trigger("evening"), Trigger("talk")]


def test_manual_trigger_busy(vault):
    r = client_for(vault, FakeController(accept=False)).post("/trigger/talk")
    assert r.json() == {"triggered": False}


def test_unknown_trigger_404(vault):
    ctrl = FakeController()
    r = client_for(vault, ctrl).post("/trigger/app_open")
    assert r.status_code == 404
    assert client_for(vault, ctrl).post("/trigger/bogus").status_code == 404
    assert ctrl.submitted == []


def test_health(vault):
    r = client_for(vault, FakeController()).get("/health")
    assert r.status_code == 200
    assert r.text.strip('"') == "ok"
