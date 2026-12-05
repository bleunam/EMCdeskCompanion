from datetime import date, datetime, timedelta

import pytest

from brain.context import (
    describe_trigger,
    build_dynamic_variables,
    first_message_for,
)
from brain.triggers import Trigger
from brain.vault import Vault

NOW = datetime(2026, 12, 5, 18, 30)
KEYS = {"now", "trigger", "profile", "open_commitments", "today", "yesterday"}


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path)


def test_dynamic_variables_keys_and_defaults(vault):
    v = build_dynamic_variables(vault, Trigger("talk"), NOW)
    assert set(v) == KEYS
    assert all(isinstance(x, str) and x for x in v.values())
    assert v["yesterday"] == "(nothing yet)"
    assert v["today"] == "(nothing yet)"
    assert v["profile"] == "(nothing yet)"
    assert v["open_commitments"] == "(nothing yet)"
    assert v["now"] == "Saturday 2026-12-05 18:30"
    assert v["trigger"] == "The user started the conversation."


def test_dynamic_variables_include_vault_data(vault):
    vault.log("Called Thomas about the arm", NOW)
    vault.log("Shipped the vault", NOW - timedelta(days=1))
    vault.add_commitment("Order servo", date(2026, 12, 6))
    vault.append_profile("Wants to ship the robot", NOW)
    v = build_dynamic_variables(vault, Trigger("evening"), NOW)
    assert "- 18:30 Called Thomas about the arm" in v["today"]
    assert "- 18:30 Shipped the vault" in v["yesterday"]
    assert "^c1" in v["open_commitments"] and "Order servo" in v["open_commitments"]
    assert "Wants to ship the robot" in v["profile"]
    assert v["trigger"] == "Evening review. Phone opens logged today: none."


def test_done_commitments_are_not_in_context(vault):
    vault.add_commitment("Order servo", date(2026, 12, 6))
    vault.complete_commitment("c1")
    v = build_dynamic_variables(vault, Trigger("talk"), NOW)
    assert v["open_commitments"] == "(nothing yet)"


def test_long_values_are_truncated(vault):
    vault.append_profile("x" * 9000, NOW)
    v = build_dynamic_variables(vault, Trigger("talk"), NOW)
    assert len(v["profile"]) <= 3000


def test_app_open_trigger_counts(vault):
    vault.log_phone("TikTok", NOW)
    vault.log_phone("TikTok", NOW)
    trig = Trigger("app_open", "TikTok")
    d = describe_trigger(trig, vault, NOW)
    assert "TikTok" in d and "2 times" in d
    assert d == "Phone event: the user opened TikTok (2 times today)."
    assert first_message_for(trig, vault, NOW) == "TikTok. Again. That's 2 times today. What are you supposed to be doing?"


def test_app_open_first_time_reads_sensibly(vault):
    vault.log_phone("TikTok", NOW)
    trig = Trigger("app_open", "TikTok")
    assert "1 time " in describe_trigger(trig, vault, NOW) + " "
    assert "1 times" not in describe_trigger(trig, vault, NOW)
    assert "1 times" not in first_message_for(trig, vault, NOW)


def test_app_open_without_app_does_not_crash(vault):
    assert describe_trigger(Trigger("app_open"), vault, NOW)
    assert first_message_for(Trigger("app_open"), vault, NOW)


def test_talk_has_no_first_message(vault):
    assert first_message_for(Trigger("talk"), vault, NOW) is None


def test_morning_and_evening_first_messages(vault):
    assert first_message_for(Trigger("morning"), vault, NOW) == (
        "Morning. Three things you're getting done today. Go."
    )
    vault.add_commitment("a", date(2026, 12, 5))
    vault.add_commitment("b", date(2026, 12, 5))
    assert first_message_for(Trigger("evening"), vault, NOW) == (
        "Day's over. You had 2 open commitments. Let's see what actually got done."
    )
    assert describe_trigger(Trigger("morning"), vault, NOW) == "Morning briefing."


def test_evening_first_message_for_one_and_none(vault):
    assert "nothing was on your list" in first_message_for(Trigger("evening"), vault, NOW)
    vault.add_commitment("a", date(2026, 12, 5))
    assert first_message_for(Trigger("evening"), vault, NOW) == "Day's over. One open commitment. Let's see if it got done."


def test_evening_trigger_lists_todays_phone_opens_only(vault):
    from datetime import timedelta
    vault.log_phone("Instagram", NOW - timedelta(days=1))  # yesterday must not count
    vault.log_phone("Instagram", NOW)
    vault.log_phone("TikTok", NOW)
    vault.log_phone("Instagram", NOW)
    assert describe_trigger(Trigger("evening"), vault, NOW) == (
        "Evening review. Phone opens logged today: Instagram 2, TikTok 1."
    )
