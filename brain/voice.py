"""One ElevenLabs conversation: context in, client tools wired, face driven, then cleanly ended."""
import queue
import sys
import threading
import time
from datetime import datetime

from elevenlabs.client import ElevenLabs
from elevenlabs.conversational_ai.conversation import Conversation, ConversationInitiationData

from brain.audio import HalfDuplexAudio
from brain.body import Body
from brain.config import Config
from brain.context import build_dynamic_variables, first_message_for
from brain.tools import build_client_tools, make_handlers
from brain.triggers import Trigger
from brain.vault import Vault

QUIT = "/quit"
CONNECT_TIMEOUT_S = 10.0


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


def run_conversation(
    cfg: Config,
    vault: Vault,
    body: Body,
    trigger: Trigger,
    *,
    text_mode: bool = False,
    max_seconds: int = 180,
) -> None:
    done = threading.Event()
    active = threading.Event()
    active.set()

    def on_speaking_change(speaking: bool) -> None:
        if active.is_set():  # a late callback must not undo the idle face
            body.face("talking" if speaking else "listening")

    body.face("listening")
    conv: Conversation | None = None
    started = False
    try:
        conv = Conversation(
            ElevenLabs(api_key=cfg.elevenlabs_api_key),
            cfg.agent_id,
            requires_auth=True,
            audio_interface=None if text_mode else HalfDuplexAudio(on_speaking_change=on_speaking_change),
            config=_initiation_data(vault, trigger, datetime.now(), text_mode),
            client_tools=build_client_tools(make_handlers(vault, body)),
            callback_agent_response=_print_agent,
            callback_user_transcript=None if text_mode else _print_user,
            callback_disconnect=lambda details: done.set(),
        )
        conv.start_session()
        started = True
        if text_mode:
            _text_loop(conv, done)
        elif not done.wait(max_seconds):
            print(f"[voice] {max_seconds} s cap reached, ending the conversation", flush=True)
    finally:
        try:
            if conv is not None:
                conv.end_session()  # also stops the SDK's client-tools thread if start failed
                if started:
                    conversation_id = conv.wait_for_session_end()
                    print(f"[voice] conversation ended ({conversation_id})", flush=True)
        finally:
            active.clear()
            body.face("neutral")
