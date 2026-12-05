"""ElevenLabs client tools: thin, never-raising wrappers around the vault and the body.

Handlers take one dict of parameters (the SDK adds `tool_call_id`, which is ignored)
and return a short string. Anything that goes wrong becomes an "Error: ..." string,
because an exception's text could be read aloud by the agent.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import TYPE_CHECKING, Callable

from elevenlabs.conversational_ai.conversation import ClientTools

from brain.vault import Vault, VaultPathError

if TYPE_CHECKING:  # brain.body is Task B1
    from brain.body import Body

log = logging.getLogger(__name__)

TOOL_NAMES = (
    "log_to_daily",
    "log_briefing",
    "add_commitment",
    "complete_commitment",
    "reschedule_commitment",
    "search_notes",
    "read_note",
    "update_profile",
    "set_mood",
)
MOOD_GESTURE = {"angry": "shake", "happy": "nod", "sad": "rest"}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# The vault already stamps each line with the time; drop clock times the agent adds itself
# ("Opened Instagram at 11:53", "11:53 Opened Instagram", "(at 11:53)").
_CLOCK_TIME = re.compile(r"\s*\(?\b(?:at|around|@)?\s*\d{1,2}:\d{2}(?:\s*[ap]\.?m\.?)?\b\)?", re.IGNORECASE)

Handler = Callable[[dict], str]


class ToolError(ValueError):
    """A problem with the agent's parameters; the message is safe to read aloud."""


def _param(params: dict, key: str) -> str:
    value = params.get(key)
    if value is None or isinstance(value, (dict, list, bool)) or not str(value).strip():
        raise ToolError(f"missing required parameter '{key}'.")
    return str(value).strip()


def _parse_due(raw: str) -> date:
    if _DATE_RE.match(raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    raise ToolError(f"due must be a real date in YYYY-MM-DD format, got '{raw or 'nothing'}'.")


def _log_text(raw: str) -> str:
    text = _CLOCK_TIME.sub("", raw)
    text = re.sub(r"\s+([.,;!?])", r"\1", " ".join(text.split())).strip(" ,;")
    if not text:
        raise ToolError("text must say what happened, not only a time.")
    return text


def _normalize_id(raw: str) -> str:
    cid = raw.strip().lstrip("^").lower()
    return f"c{cid}" if cid.isdigit() else cid


def _safe(name: str, fn: Callable[[dict], str]) -> Handler:
    def handler(params: dict) -> str:
        try:
            if not isinstance(params, dict):
                raise ToolError("parameters must be an object.")
            return fn(params)
        except (ToolError, VaultPathError) as e:
            return f"Error: {e}"
        except FileNotFoundError:
            return "Error: note not found."
        except Exception as e:  # noqa: BLE001 - tools must never raise
            log.exception("tool %s failed", name)
            return f"Error: {name} failed ({type(e).__name__})."

    return handler


def make_handlers(
    vault: Vault, body: "Body", clock: Callable[[], datetime] = datetime.now
) -> dict[str, Handler]:
    def log_to_daily(p: dict) -> str:
        vault.log(_log_text(_param(p, "text")), clock())
        return "Saved to today's log."

    def log_briefing(p: dict) -> str:
        vault.log_briefing(_log_text(_param(p, "text")), clock())
        return "Saved to today's briefings."

    def add_commitment(p: dict) -> str:
        text = _param(p, "text")
        due = _parse_due(str(p.get("due") or "").strip())
        cid = vault.add_commitment(text, due)
        return f"Saved commitment {cid} due {due.isoformat()}."

    def complete_commitment(p: dict) -> str:
        cid = _normalize_id(_param(p, "id"))
        if vault.complete_commitment(cid):
            return f"Marked {cid} done."
        return f"Error: no open commitment {cid}."

    def reschedule_commitment(p: dict) -> str:
        cid = _normalize_id(_param(p, "id"))
        due = _parse_due(str(p.get("due") or "").strip())
        if vault.reschedule_commitment(cid, due):
            return f"Moved {cid} to {due.isoformat()}."
        return f"Error: no open commitment {cid}."

    def search_notes(p: dict) -> str:
        hits = vault.search(_param(p, "query"))
        if not hits:
            return "No notes found."
        return "\n".join(f"{h.path}: {h.snippet}" for h in hits)

    def read_note(p: dict) -> str:
        return vault.read(_param(p, "path"))

    def update_profile(p: dict) -> str:
        vault.append_profile(_param(p, "text"), clock())
        return "Saved to your profile."

    def set_mood(p: dict) -> str:
        mood = str(p.get("mood") or "neutral").strip().lower()
        body.face(mood)
        gesture = MOOD_GESTURE.get(mood)
        if gesture:
            body.move(gesture)
        return "ok"

    fns = {
        "log_to_daily": log_to_daily,
        "log_briefing": log_briefing,
        "add_commitment": add_commitment,
        "complete_commitment": complete_commitment,
        "reschedule_commitment": reschedule_commitment,
        "search_notes": search_notes,
        "read_note": read_note,
        "update_profile": update_profile,
        "set_mood": set_mood,
    }
    return {name: _safe(name, fn) for name, fn in fns.items()}


def build_client_tools(handlers: dict[str, Handler]) -> ClientTools:
    tools = ClientTools()
    for name, fn in handlers.items():
        tools.register(name, fn)
    return tools
