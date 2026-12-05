from datetime import date, datetime

import pytest
from elevenlabs.conversational_ai.conversation import ClientTools

from brain.tools import MOOD_GESTURE, TOOL_NAMES, build_client_tools, make_handlers
from brain.vault import Vault

NOW = datetime(2026, 12, 5, 9, 12)


class FakeBody:
    """Local stand-in for brain.body.FakeBody (Task B1): same methods, same log format."""

    def __init__(self):
        self.log: list[str] = []

    def face(self, mood):
        self.log.append(f"FACE {mood}")

    def move(self, gesture):
        self.log.append(f"MOVE {gesture}")

    def on_button(self, cb):
        pass

    def close(self):
        pass


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path)


@pytest.fixture
def body():
    return FakeBody()


@pytest.fixture
def h(vault, body):
    return make_handlers(vault, body, clock=lambda: NOW)


def test_handlers_cover_exactly_the_tool_names(h):
    assert set(h) == set(TOOL_NAMES)
    assert TOOL_NAMES == (
        "log_to_daily", "add_commitment", "complete_commitment", "search_notes",
        "read_note", "update_profile", "set_mood",
    )


def test_log_to_daily_saves(h, vault):
    assert h["log_to_daily"]({"text": "Call with Thomas"}) == "Saved to today's log."
    assert "- 09:12 Call with Thomas" in vault.read_daily(NOW.date())


def test_add_commitment_saves_and_returns_id(h, vault):
    assert h["add_commitment"]({"text": "Order servo", "due": "2026-12-06"}) == "Saved commitment c1 due 2026-12-06."
    assert [c.id for c in vault.open_commitments()] == ["c1"]


@pytest.mark.parametrize("due", ["tomorrow", "", "06.12.2026", "2026-13-40", "20261206", None])
def test_add_commitment_bad_due_is_error_not_crash(h, vault, due):
    out = h["add_commitment"]({"text": "x", "due": due})
    assert out.startswith("Error:") and "YYYY-MM-DD" in out
    assert vault.open_commitments() == []


@pytest.mark.parametrize("name", [n for n in TOOL_NAMES if n != "set_mood"])
def test_missing_param_is_error(h, name):
    assert h[name]({}).startswith("Error:")


@pytest.mark.parametrize("name", TOOL_NAMES)
def test_garbage_params_never_raise(h, name):
    for params in (None, "oops", [], {"text": None, "due": 5, "id": [], "query": {}, "path": 3, "mood": 1}):
        assert isinstance(h[name](params), str)


def test_complete_commitment(h, vault):
    vault.add_commitment("Order servo", date(2026, 12, 6))
    assert h["complete_commitment"]({"id": "c1"}) == "Marked c1 done."
    assert h["complete_commitment"]({"id": "c1"}) == "Error: no open commitment c1."
    assert h["complete_commitment"]({"id": "c99"}) == "Error: no open commitment c99."


def test_search_notes(h, vault):
    vault.log("Servo is too weak", NOW)
    out = h["search_notes"]({"query": "servo"})
    assert out.startswith("Daily/2026-12-05.md: ")
    assert "Servo is too weak" in out
    assert h["search_notes"]({"query": "nonexistentword"}) == "No notes found."


def test_read_note(h, vault):
    vault.log("hello", NOW)
    assert "- 09:12 hello" in h["read_note"]({"path": "Daily/2026-12-05.md"})


@pytest.mark.parametrize("path", ["../../etc/passwd", "/etc/passwd", "~/.ssh/id_rsa", "Daily/../../x"])
def test_read_note_escape_is_error(h, path):
    assert h["read_note"]({"path": path}).startswith("Error:")


def test_read_note_missing_file_is_error_without_local_paths(h, vault):
    out = h["read_note"]({"path": "Nope.md"})
    assert out.startswith("Error:") and str(vault.root) not in out


def test_update_profile(h, vault):
    assert h["update_profile"]({"text": "Wants to quit TikTok"}).startswith("Saved")
    assert "Wants to quit TikTok" in vault.read_profile()


def test_set_mood_drives_body(h, body):
    assert h["set_mood"]({"mood": "angry"}) == "ok"
    assert body.log == ["FACE angry", "MOVE shake"]


def test_set_mood_without_gesture(h, body):
    assert h["set_mood"]({"mood": "thinking"}) == "ok"
    assert body.log == ["FACE thinking"]
    assert MOOD_GESTURE == {"angry": "shake", "happy": "nod", "sad": "rest"}


def test_body_failure_is_error_not_crash(vault):
    class Broken(FakeBody):
        def face(self, mood):
            raise OSError("serial unplugged")

    out = make_handlers(vault, Broken(), clock=lambda: NOW)["set_mood"]({"mood": "happy"})
    assert out.startswith("Error:")


def test_tool_call_id_is_ignored(h, vault):
    vault.add_commitment("Order servo", date(2026, 12, 6))
    vault.log("servo", NOW)
    ok = {
        "log_to_daily": {"text": "t"},
        "add_commitment": {"text": "x", "due": "2026-12-07"},
        "complete_commitment": {"id": "c1"},
        "search_notes": {"query": "servo"},
        "read_note": {"path": "Commitments.md"},
        "update_profile": {"text": "p"},
        "set_mood": {"mood": "happy"},
    }
    for name, params in ok.items():
        out = h[name]({**params, "tool_call_id": "abc"})
        assert not out.startswith("Error:"), (name, out)


def test_build_client_tools_registers_every_handler(h):
    ct = build_client_tools(h)
    assert isinstance(ct, ClientTools)
    assert all(ct.is_registered(n) for n in TOOL_NAMES)
    assert ct.tools["log_to_daily"][1] is False  # sync
