"""One ElevenLabs conversation: context in, client tools wired, face driven, then cleanly ended."""
import queue
import re
import sys
import threading
import time
from datetime import datetime

from elevenlabs.client import ElevenLabs
from elevenlabs.conversational_ai.conversation import Conversation, ConversationInitiationData

from brain.audio import HalfDuplexAudio
from brain.body import Body
from brain.config import Config
from brain.context import build_dynamic_variables, describe_trigger, first_message_for
from brain.controller import LiveEvents
from brain.tools import build_client_tools, make_handlers
from brain.triggers import Trigger
from brain.vault import Vault

QUIT = "/quit"
CONNECT_TIMEOUT_S = 10.0
IDLE_S = 20.0  # silence fallback when the agent doesn't call end_call
AFTER_LINE_S = 12.0  # ...but always leave this long to answer the robot's latest line (re-prompts too)
MAX_QUIET_S = 45.0  # ...and end anyway after this long without the user saying anything
GOODBYE_S = 2.0  # after a spoken goodbye, this much quiet ends the call even without end_call
VOICE_HOLD_S = 4.0  # someone talked into the mic this recently: the silence fallback waits
POLL_S = 0.25

_GOODBYE = re.compile(
    r"\b(good ?bye|bye|talk (to you )?later|see (you|ya)( later)?|catch you later)\b[.!]*$", re.IGNORECASE
)


def is_goodbye(text: str) -> bool:
    """True when the robot's reply ends on a goodbye ("...Now go. Bye.", "Talk later!")."""
    last = re.split(r"(?<=[.!?])\s+", (text or "").strip())[-1]
    return bool(_GOODBYE.search(last))


class IdleTimer:
    """How long the user has been quiet, counted from the end of the robot's reply to them.

    The robot's own re-prompts ("You there?") don't restart the count; only the user speaking does.
    But the user always gets `after_line_s` to answer the robot's latest line, and `max_quiet_s`
    without the user saying anything ends the call even if the robot keeps re-prompting.
    """

    def __init__(
        self, idle_s: float = IDLE_S, after_line_s: float = AFTER_LINE_S, max_quiet_s: float = MAX_QUIET_S
    ) -> None:
        self.idle_s = idle_s
        self.after_line_s = after_line_s
        self.max_quiet_s = max_quiet_s
        self._last_line_end: float | None = None  # when the robot last stopped talking
        self._lock = threading.Lock()
        self._speaking = False
        self._since: float | None = None  # None until the robot finished its first turn
        self._waiting_for_reply = True
        self._goodbye = False
        self._goodbye_done: float | None = None  # when the robot finished saying goodbye
        self._last_voice: float | None = None  # last loud mic chunk (the turn may still be open)
        self.last_voice_level = 0.0
        self.held_by_voice = False  # the fallback would have ended the call, but someone was talking

    def speaking_changed(self, speaking: bool, now: float) -> None:
        with self._lock:
            self._speaking = speaking
            if not speaking:
                self._last_line_end = now
            if self._goodbye:
                self._goodbye_done = None if speaking else now
            if not speaking and self._waiting_for_reply:
                self._since = now
                self._waiting_for_reply = False

    def user_spoke(self, now: float) -> None:
        with self._lock:
            self._since = now
            self._waiting_for_reply = True
            self._goodbye = False
            self._goodbye_done = None

    def voice_heard(self, now: float, level: float = 0.0) -> None:
        """The mic picked up someone talking. Until they stop, the server can't close the user's
        turn (no transcript arrives), so the silence fallback must not hang up on them."""
        with self._lock:
            self._last_voice = now
            self.last_voice_level = level

    def goodbye_heard(self, now: float) -> None:
        """The robot said goodbye: once it stops talking, a short silence is enough to end."""
        with self._lock:
            self._goodbye = True
            self._goodbye_done = None if self._speaking else now

    def expired(self, now: float) -> bool:
        with self._lock:
            if self._speaking:
                return False
            if self._goodbye_done is not None and now - self._goodbye_done > GOODBYE_S:
                return True
            if self._since is None:
                return False
            quiet = now - self._since
            since_line = now - (self._last_line_end if self._last_line_end is not None else self._since)
            if not (quiet > self.max_quiet_s or (quiet > self.idle_s and since_line > self.after_line_s)):
                return False
            if self._last_voice is not None and now - self._last_voice < VOICE_HOLD_S:
                self.held_by_voice = True
                return False
            return True


class ConversationFace:
    """The face during one conversation: the agent's mood stays on screen while the robot talks.

    No mood (or `neutral`): the face switches between `talking` and `listening` as before.
    A mood from `set_mood` (angry, happy...): the face keeps it, and `TALK 1|0` adds the talking bounce.
    Passed to the tools in place of the body, so `set_mood` goes through here.
    """

    _NO_MOOD = ("neutral", "listening", "talking")

    def __init__(self, body: Body) -> None:
        self._body = body
        self._lock = threading.Lock()
        self._mood: str | None = None
        self._is_speaking = False
        self._active = True
        self._shown: str | None = None
        self._talk_on = False  # what the ESP32 is doing now
        self._update()

    def face(self, mood: str) -> None:
        with self._lock:
            self._mood = None if mood in self._NO_MOOD else mood
            self._update()

    def speaking(self, speaking: bool) -> None:
        with self._lock:
            self._is_speaking = speaking
            self._update()

    def move(self, gesture: str) -> None:
        if self._active:
            self._body.move(gesture)

    def talk(self, on: bool) -> None:
        self.speaking(on)

    def on_button(self, cb) -> None:
        self._body.on_button(cb)

    def close(self) -> None:
        with self._lock:
            self._active = False

    def _update(self) -> None:
        if not self._active:  # a late callback must not undo the idle face
            return
        shown = self._mood or ("talking" if self._is_speaking else "listening")
        if shown != self._shown:
            self._body.face(shown)
            self._shown = shown
            self._talk_on = shown == "talking"  # the ESP32 resets the bounce on every FACE
        if self._mood and self._talk_on != self._is_speaking:
            self._body.talk(self._is_speaking)
            self._talk_on = self._is_speaking


def _call_out(face: ConversationFace) -> None:
    face.face("angry")
    face.move("shake")


def _phone_event_now(conv: Conversation, vault: Vault, face: ConversationFace, event: Trigger) -> None:
    """A phone event in the middle of a conversation: the robot reacts now, in this conversation."""
    _call_out(face)
    note = describe_trigger(event, vault, datetime.now())  # "Phone event: the user opened Instagram (3 times today)."
    print(f"\n[phone] {note}", flush=True)
    conv.send_user_message(f"{note} It happened just now, during this conversation.")


def _print_agent(text: str) -> None:
    print(f"\nRobot: {text}", flush=True)


def _print_user(text: str) -> None:
    print(f"You:   {text}", flush=True)


def _initiation_data(
    vault: Vault, trigger: Trigger, now: datetime, text_mode: bool
) -> ConversationInitiationData:
    first = first_message_for(trigger, vault, now)
    override: dict = {"agent": {"first_message": first}} if first else {}
    if text_mode:
        # Needed (checked 2026-12-05, SDK 2.81.0): with audio_interface=None the SDK only sets
        # `text_only` at the override's top level, which the server drops. The call then runs as
        # voice, TTS minutes are spent and typed lines never get an answer. The agent's Security
        # tab must allow the `conversation.text_only` override.
        override["conversation"] = {"text_only": True}
    return ConversationInitiationData(
        dynamic_variables=build_dynamic_variables(vault, trigger, now),
        conversation_config_override=override,
    )


def _send_when_connected(conv: Conversation, text: str, done: threading.Event) -> None:
    """send_user_message raises until the websocket is up; retry briefly instead of losing the line."""
    deadline = time.monotonic() + CONNECT_TIMEOUT_S
    while True:
        try:
            conv.send_user_message(text)
            return
        except RuntimeError:
            if done.is_set() or time.monotonic() > deadline:
                raise
            time.sleep(0.1)


def _text_loop(conv: Conversation, done: threading.Event) -> None:
    lines: queue.Queue[str | None] = queue.Queue()

    def read_stdin() -> None:
        for line in sys.stdin:
            lines.put(line.rstrip("\n"))
        lines.put(None)  # EOF

    threading.Thread(target=read_stdin, name="stdin", daemon=True).start()
    print(f"(type to talk, {QUIT} to stop)", flush=True)
    while not done.is_set():
        try:
            line = lines.get(timeout=0.2)
        except queue.Empty:
            continue
        if line is None or line.strip() == QUIT:
            return
        if line.strip():
            _send_when_connected(conv, line.strip(), done)


def _wait_voice(done: threading.Event, idle: IdleTimer, max_seconds: float) -> None:
    """Until the agent hangs up, the user stays quiet for IDLE_S, or the hard cap is reached."""
    deadline = time.monotonic() + max_seconds
    told = False
    while not done.wait(min(POLL_S, max_seconds)):
        now = time.monotonic()
        expired = idle.expired(now)
        if idle.held_by_voice and not told:
            told = True
            print(
                f"[voice] still hearing someone talk (mic level {idle.last_voice_level:.0f}), "
                "keeping the call open until they stop",
                flush=True,
            )
        if expired:
            print("[voice] quiet after the robot's last line, ending the conversation", flush=True)
            return
        if now >= deadline:
            print(f"[voice] {max_seconds} s cap reached, ending the conversation", flush=True)
            return


def run_conversation(
    cfg: Config,
    vault: Vault,
    body: Body,
    trigger: Trigger,
    *,
    text_mode: bool = False,
    max_seconds: int = 180,
    live: LiveEvents | None = None,
) -> None:
    done = threading.Event()
    idle = IdleTimer()
    face = ConversationFace(body)
    if trigger.kind == "app_open":  # the opening line is a call-out: the face says so from the start
        _call_out(face)

    def on_speaking_change(speaking: bool) -> None:
        idle.speaking_changed(speaking, time.monotonic())
        face.speaking(speaking)

    def on_user_transcript(text: str) -> None:
        idle.user_spoke(time.monotonic())
        _print_user(text)

    def on_agent_response(text: str) -> None:
        _print_agent(text)
        if is_goodbye(text):
            idle.goodbye_heard(time.monotonic())

    conv: Conversation | None = None
    started = False
    try:
        conv = Conversation(
            ElevenLabs(api_key=cfg.elevenlabs_api_key),
            cfg.agent_id,
            requires_auth=True,
            audio_interface=None if text_mode else HalfDuplexAudio(
                on_speaking_change=on_speaking_change, on_voice=lambda level: idle.voice_heard(time.monotonic(), level)
            ),
            config=_initiation_data(vault, trigger, datetime.now(), text_mode),
            client_tools=build_client_tools(make_handlers(vault, face)),
            callback_agent_response=_print_agent if text_mode else on_agent_response,
            callback_user_transcript=None if text_mode else on_user_transcript,
            callback_disconnect=lambda details: done.set(),
        )
        conv.start_session()
        started = True
        if live is not None:
            live.attach(lambda event: _phone_event_now(conv, vault, face, event))
        if text_mode:
            _text_loop(conv, done)
        else:
            _wait_voice(done, idle, max_seconds)
    finally:
        if live is not None:
            live.detach()
        try:
            if conv is not None:
                conv.end_session()  # also stops the SDK's client-tools thread if start failed
                if started:
                    conversation_id = conv.wait_for_session_end()
                    print(f"[voice] conversation ended ({conversation_id})", flush=True)
        finally:
            face.close()
            body.face("neutral")
