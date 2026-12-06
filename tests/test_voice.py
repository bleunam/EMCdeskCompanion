"""run_conversation with a fake SDK Conversation: no network, no audio, no minutes spent."""
import io
import threading
from datetime import datetime
from pathlib import Path

import pytest

import brain.voice as voice
from brain.body import FakeBody
from brain.config import Config
from brain.triggers import Trigger
from brain.vault import Vault


class FakeConversation:
    instances: list["FakeConversation"] = []
    fail_on_start = False
    end_by_agent_after_s: float | None = None

    def __init__(self, client, agent_id, user_id=None, *, requires_auth, audio_interface=None,
                 config=None, client_tools=None, callback_agent_response=None,
                 callback_user_transcript=None, callback_disconnect=None, **kw):
        self.agent_id = agent_id
        self.requires_auth = requires_auth
        self.audio_interface = audio_interface
        self.config = config
        self.client_tools = client_tools
        self.callback_disconnect = callback_disconnect
        self.sent: list[str] = []
        self.calls: list[str] = []
        FakeConversation.instances.append(self)

    def start_session(self):
        self.calls.append("start")
        if self.fail_on_start:
            raise RuntimeError("no network")
        if isinstance(self.audio_interface, tuple):  # robot speaks one sentence
            _, on_speaking_change = self.audio_interface
            on_speaking_change(True)
            on_speaking_change(False)
        if self.end_by_agent_after_s is not None:
            threading.Timer(self.end_by_agent_after_s, self._agent_hangs_up).start()

    def _agent_hangs_up(self):
        self.callback_disconnect(object())

    def send_user_message(self, text):
        self.sent.append(text)

    def end_session(self):
        self.calls.append("end")

    def wait_for_session_end(self):
        self.calls.append("wait")
        return "conv_123"


@pytest.fixture(autouse=True)
def fake_sdk(monkeypatch):
    FakeConversation.instances = []
    FakeConversation.fail_on_start = False
    FakeConversation.end_by_agent_after_s = None
    monkeypatch.setattr(voice, "Conversation", FakeConversation)
    monkeypatch.setattr(voice, "ElevenLabs", lambda api_key: object())
    monkeypatch.setattr(voice, "HalfDuplexAudio", lambda on_speaking_change=None, on_voice=None: ("audio", on_speaking_change))


@pytest.fixture
def cfg(tmp_path):
    return Config("key", "agent_x", tmp_path, None)


@pytest.fixture
def vault(tmp_path):
    return Vault(tmp_path)


def test_text_mode_sends_lines_until_quit(cfg, vault, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("hello\n\nI ordered the servo\n/quit\nnever sent\n"))
    body = FakeBody()
    voice.run_conversation(cfg, vault, body, Trigger("talk"), text_mode=True)
    conv = FakeConversation.instances[0]
    assert conv.audio_interface is None
    assert conv.agent_id == "agent_x" and conv.requires_auth is True
    assert conv.sent == ["hello", "I ordered the servo"]
    assert conv.calls == ["start", "end", "wait"]
    assert body.log == ["FACE listening", "FACE neutral"]


def test_text_mode_stops_at_eof(cfg, vault, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("one line\n"))
    voice.run_conversation(cfg, vault, FakeBody(), Trigger("talk"), text_mode=True)
    assert FakeConversation.instances[0].sent == ["one line"]


def test_talk_has_no_first_message_override(cfg, vault, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    voice.run_conversation(cfg, vault, FakeBody(), Trigger("talk"), text_mode=True)
    config = FakeConversation.instances[0].config
    assert config.conversation_config_override == {"conversation": {"text_only": True}}
    assert set(config.dynamic_variables) == {"now", "trigger", "profile", "open_commitments", "today", "yesterday"}


def test_app_open_overrides_first_message(cfg, vault, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    now = datetime.now()
    vault.log_phone("TikTok", now)
    vault.log_phone("TikTok", now)
    voice.run_conversation(cfg, vault, FakeBody(), Trigger("app_open", "TikTok"), text_mode=True)
    override = FakeConversation.instances[0].config.conversation_config_override
    assert override == {"agent": {"first_message": "TikTok. Again. That's 2 times today. What are you supposed to be doing?"},
                        "conversation": {"text_only": True}}


def test_voice_mode_is_not_text_only(cfg, vault):
    voice.run_conversation(cfg, vault, FakeBody(), Trigger("talk"), max_seconds=0.01)
    assert FakeConversation.instances[0].config.conversation_config_override == {}


def test_client_tools_are_registered(cfg, vault, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    voice.run_conversation(cfg, vault, FakeBody(), Trigger("talk"), text_mode=True)
    tools = FakeConversation.instances[0].client_tools
    assert tools.is_registered("log_to_daily") and tools.is_registered("set_mood")


def test_voice_mode_waits_for_agent_hangup(cfg, vault):
    FakeConversation.end_by_agent_after_s = 0.05
    body = FakeBody()
    voice.run_conversation(cfg, vault, body, Trigger("talk"), max_seconds=5)
    conv = FakeConversation.instances[0]
    audio, on_speaking_change = conv.audio_interface
    assert audio == "audio"
    assert conv.calls == ["start", "end", "wait"]
    assert body.log == ["FACE listening", "FACE talking", "FACE listening", "FACE neutral"]
    on_speaking_change(True)  # late callback after the end: face stays neutral
    assert body.log[-1] == "FACE neutral"


def test_voice_mode_hard_cap(cfg, vault):
    voice.run_conversation(cfg, vault, FakeBody(), Trigger("talk"), max_seconds=0.05)
    assert FakeConversation.instances[0].calls == ["start", "end", "wait"]


def test_start_failure_still_resets_face(cfg, vault):
    FakeConversation.fail_on_start = True
    body = FakeBody()
    with pytest.raises(RuntimeError, match="no network"):
        voice.run_conversation(cfg, vault, body, Trigger("talk"), max_seconds=1)
    assert body.log[-1] == "FACE neutral"
    assert FakeConversation.instances[0].calls == ["start", "end"]  # tools thread stopped, no wait


# --- silence fallback: end the call when the user stays quiet after the robot finished talking ---

def test_idle_not_expired_before_robot_finished_first_turn():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    assert not t.expired(now=100)  # robot still talking: never idle


def test_idle_counts_from_end_of_robot_reply():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    assert not t.expired(now=24)
    assert t.expired(now=26)


def test_robot_reprompt_does_not_reset_idle():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    t.speaking_changed(True, now=12)   # "You there?"
    t.speaking_changed(False, now=14)
    assert t.expired(now=27)            # 22 s since the reply, 13 s since the re-prompt


def test_reprompt_leaves_time_to_answer_its_last_line():
    t = voice.IdleTimer(idle_s=20, after_line_s=12)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    t.speaking_changed(True, now=16)   # "Please make sure you are well away..."
    t.speaking_changed(False, now=18)
    assert not t.expired(now=26)        # only 8 s after its last line
    assert not t.expired(now=30)
    assert t.expired(now=31)


def test_endless_reprompts_still_end():
    t = voice.IdleTimer(idle_s=20, after_line_s=12, max_quiet_s=45)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    for start in (15, 27, 39):         # re-prompts every 12 s
        t.speaking_changed(True, now=start)
        t.speaking_changed(False, now=start + 2)
    assert not t.expired(now=49)
    assert t.expired(now=51)            # 46 s without the user saying anything


def test_user_speech_restarts_idle_after_next_reply():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    t.user_spoke(now=20)
    t.speaking_changed(True, now=21)
    t.speaking_changed(False, now=30)
    assert not t.expired(now=49)
    assert t.expired(now=51)


def test_user_speech_without_reply_counts_from_speech():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    t.user_spoke(now=20)
    assert not t.expired(now=39)
    assert t.expired(now=41)


# --- the agent's mood stays on screen while the robot talks ---

def test_face_without_mood_switches_talking_and_listening():
    body = FakeBody()
    f = voice.ConversationFace(body)
    f.speaking(True)
    f.speaking(False)
    assert body.log == ["FACE listening", "FACE talking", "FACE listening"]


def test_mood_set_while_talking_keeps_talking_on_top():
    body = FakeBody()
    f = voice.ConversationFace(body)
    f.speaking(True)
    body.log.clear()
    f.face("angry")
    f.speaking(False)
    f.speaking(True)
    assert body.log == ["FACE angry", "TALK 1", "TALK 0", "TALK 1"]


def test_mood_set_while_quiet_then_talking():
    body = FakeBody()
    f = voice.ConversationFace(body)
    body.log.clear()
    f.face("happy")
    f.speaking(True)
    assert body.log == ["FACE happy", "TALK 1"]


def test_neutral_mood_goes_back_to_listening_face():
    body = FakeBody()
    f = voice.ConversationFace(body)
    f.face("sad")
    body.log.clear()
    f.face("neutral")
    f.speaking(True)
    assert body.log == ["FACE listening", "FACE talking"]


def test_same_face_is_not_resent():
    body = FakeBody()
    f = voice.ConversationFace(body)
    f.face("angry")
    body.log.clear()
    f.face("angry")
    assert body.log == []


def test_closed_face_ignores_late_updates():
    body = FakeBody()
    f = voice.ConversationFace(body)
    f.close()
    body.log.clear()
    f.speaking(True)
    f.face("angry")
    assert body.log == []


def test_tools_drive_the_conversation_face(cfg, vault, monkeypatch):
    seen = []
    real = voice.make_handlers
    monkeypatch.setattr(voice, "make_handlers", lambda v, b: seen.append(b) or real(v, b))
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    body = FakeBody()
    voice.run_conversation(cfg, vault, body, Trigger("talk"), text_mode=True)
    assert isinstance(seen[0], voice.ConversationFace)
    assert body.log == ["FACE listening", "FACE neutral"]
    seen[0].move("nod")  # a tool call after the end: ignored
    assert body.log[-1] == "FACE neutral"


def test_face_forwards_gestures_while_active():
    body = FakeBody()
    voice.ConversationFace(body).move("nod")
    assert body.log[-1] == "MOVE nod"


# --- goodbye fallback: the robot said bye but end_call never arrived ---

@pytest.mark.parametrize("text", [
    "Bye, take care of yourself. Talk later.",
    "Fine. Go order it. Bye!",
    "Goodbye.",
    "Now get back to it. See you.",
    "Later, then. Catch you later."
])
def test_goodbye_lines(text):
    assert voice.is_goodbye(text)


@pytest.mark.parametrize("text", [
    "Bye-bye excuses. What's the plan for the servo?",
    "Do it later? No. Do it now.",
    "Talk later about the slides?",
    "Fine, I'll ask you about it later.",
    "",
])
def test_not_goodbye_lines(text):
    assert not voice.is_goodbye(text)


def test_goodbye_ends_after_short_quiet():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.goodbye_heard(now=0.5)          # text arrives while the audio plays
    assert not t.expired(now=5)       # still talking
    t.speaking_changed(False, now=6)
    assert not t.expired(now=7)
    assert t.expired(now=8.5)


def test_user_answer_cancels_goodbye():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.goodbye_heard(now=0.5)
    t.speaking_changed(False, now=2)
    t.user_spoke(now=3)               # "wait, one more thing"
    assert not t.expired(now=10)


# --- people talking near the mic: the server can't close the turn, so don't hang up on them ---

def test_voice_in_the_room_holds_the_call_open():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    for s in range(6, 40):
        t.voice_heard(now=s, level=900)      # long side conversation, no transcript yet
    assert not t.expired(now=41)
    assert t.held_by_voice and t.last_voice_level == 900
    assert t.expired(now=39 + voice.VOICE_HOLD_S + 0.1)  # they stopped and no reply came


def test_voice_also_holds_past_max_quiet():
    t = voice.IdleTimer(idle_s=20, max_quiet_s=45)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    t.voice_heard(now=59)
    assert not t.expired(now=60)


def test_voice_does_not_block_a_goodbye():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.goodbye_heard(now=0.5)
    t.speaking_changed(False, now=2)
    t.voice_heard(now=4)                     # the room keeps chatting after the goodbye
    assert t.expired(now=4.5)


def test_no_hold_message_without_voice():
    t = voice.IdleTimer(idle_s=20)
    t.speaking_changed(True, now=0)
    t.speaking_changed(False, now=5)
    assert t.expired(now=30)
    assert not t.held_by_voice


# --- phone events: angry face from the first line, and mid-conversation events reach the agent ---

def test_app_open_starts_with_angry_face(cfg, vault, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    body = FakeBody()
    voice.run_conversation(cfg, vault, body, Trigger("app_open", "Instagram"), text_mode=True)
    assert body.log[:3] == ["FACE listening", "FACE angry", "MOVE shake"]


def test_phone_event_mid_conversation_reaches_agent(cfg, vault, monkeypatch):
    from brain.controller import LiveEvents
    from datetime import datetime
    live = LiveEvents()
    delivered = []

    class StdinThatOpensInstagram(io.StringIO):
        def __iter__(self):
            vault.log_phone("Instagram", datetime.now())
            delivered.append(live.deliver(Trigger("app_open", "Instagram")))
            return iter([])

    monkeypatch.setattr("sys.stdin", StdinThatOpensInstagram(""))
    body = FakeBody()
    voice.run_conversation(cfg, vault, body, Trigger("talk"), text_mode=True, live=live)
    conv = FakeConversation.instances[0]
    assert delivered == [True]
    assert conv.sent == ["Phone event: the user opened Instagram (1 time today). "
                         "It happened just now, during this conversation."]
    assert "FACE angry" in body.log and "MOVE shake" in body.log
    assert live.deliver(Trigger("app_open", "Instagram")) is False  # detached after the end
