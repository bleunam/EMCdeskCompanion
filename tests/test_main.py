from datetime import date
from pathlib import Path

import pytest

import brain.__main__ as entry
from brain.body import FakeBody
from brain.config import Config
from brain.triggers import Trigger
from brain.vault import Vault


@pytest.fixture
def runs(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(entry, "load_config", lambda: Config("k", "a", tmp_path, "/dev/nope"))
    monkeypatch.setattr(entry, "run_conversation",
                        lambda cfg, vault, body, trigger, **kw: calls.append((body, trigger, kw)))
    return calls


def test_parse_args_defaults():
    args = entry.parse_args([])
    assert args.text is False and args.trigger is None and args.app == "Instagram" and args.no_body is False


def test_parse_args_rejects_unknown_trigger():
    with pytest.raises(SystemExit):
        entry.parse_args(["--trigger", "lunch"])


def test_text_mode_runs_one_conversation(runs):
    assert entry.main(["--text", "--no-body"]) == 0
    [(body, trigger, kw)] = runs
    assert trigger == Trigger("talk")
    assert kw == {"text_mode": True}
    assert isinstance(body, FakeBody)


def test_text_mode_app_open_logs_the_event_first(runs, tmp_path):
    entry.main(["--text", "--no-body", "--trigger", "app_open", "--app", "Instagram"])
    [(_, trigger, _)] = runs
    assert trigger == Trigger("app_open", "Instagram")
    assert Vault(tmp_path).phone_opens(date.today(), "Instagram") == 1


def test_text_mode_app_only_for_app_open(runs):
    entry.main(["--text", "--no-body", "--trigger", "evening", "--app", "Instagram"])
    assert runs[0][1] == Trigger("evening")


def test_missing_config_exits_with_message(monkeypatch, capsys):
    def broken():
        raise ValueError("Missing setting(s) in .env: AGENT_ID")
    monkeypatch.setattr(entry, "load_config", broken)
    assert entry.main(["--text"]) == 2
    assert "AGENT_ID" in capsys.readouterr().err


def test_keyboard_keys_pick_the_conversation():
    from brain.__main__ import keyboard_trigger
    assert keyboard_trigger("", "Instagram") == Trigger("talk")
    assert keyboard_trigger("t", "Instagram") == Trigger("talk")
    assert keyboard_trigger("m", "Instagram") == Trigger("morning")
    assert keyboard_trigger(" E \n", "Instagram") == Trigger("evening")
    assert keyboard_trigger("i", "Instagram") == Trigger("app_open", "Instagram")
    assert keyboard_trigger("x", "Instagram") is None
