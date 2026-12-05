"""Dynamic variables and first messages for an ElevenLabs conversation."""
from __future__ import annotations

from datetime import datetime, timedelta

from brain.triggers import Trigger
from brain.vault import Vault

# Tough-coach opening lines (agent/personality.md). Short: the agent's rules allow two sentences.
MORNING_FIRST = "Morning. Three things you're getting done today. Go."
EVENING_FIRST = "Day's over. You had {n} open commitments. Let's see what actually got done."
EVENING_FIRST_ONE = "Day's over. One open commitment. Let's see if it got done."
EVENING_FIRST_NONE = "Day's over and nothing was on your list. So, what did you get done?"
APP_OPEN_FIRST = "{app}. Again. That's {n} times today. What are you supposed to be doing?"
# Reads sensibly for the very first open of the day ("1 times" does not).
APP_OPEN_FIRST_ONCE = "{app}? Already? What are you supposed to be doing right now?"

EMPTY = "(nothing yet)"
MAX_CHARS = 3000
_TRUNCATED = "\n…(truncated)"


def _clip(text: str | None) -> str:
    text = (text or "").strip()
    if not text:
        return EMPTY
    if len(text) > MAX_CHARS:
        return text[: MAX_CHARS - len(_TRUNCATED)] + _TRUNCATED
    return text


def _open_commitment_lines(vault: Vault) -> list[str]:
    return [
        f"- [ ] {c.text}" + (f" (due {c.due})" if c.due else "") + f" ^{c.id}"
        for c in vault.open_commitments()
    ]


def _app_opens(trigger: Trigger, vault: Vault, now: datetime) -> int:
    return vault.phone_opens(now.date(), trigger.app)


def describe_trigger(trigger: Trigger, vault: Vault, now: datetime) -> str:
    if trigger.kind == "morning":
        return "Morning briefing."
    if trigger.kind == "evening":
        counts = vault.phone_counts(now.date())
        opens = ", ".join(f"{app} {n}" for app, n in counts.items()) or "none"
        return f"Evening review. Phone opens logged today: {opens}."
    if trigger.kind == "app_open":
        app = trigger.app or "an app"
        n = _app_opens(trigger, vault, now)
        return f"Phone event: the user opened {app} ({n} {'time' if n == 1 else 'times'} today)."
    return "The user started the conversation."


def first_message_for(trigger: Trigger, vault: Vault, now: datetime) -> str | None:
    if trigger.kind == "morning":
        return MORNING_FIRST
    if trigger.kind == "evening":
        n = len(vault.open_commitments())
        if n == 0:
            return EVENING_FIRST_NONE
        return EVENING_FIRST_ONE if n == 1 else EVENING_FIRST.format(n=n)
    if trigger.kind == "app_open":
        app = trigger.app or "Your phone"
        n = _app_opens(trigger, vault, now)
        template = APP_OPEN_FIRST_ONCE if n <= 1 else APP_OPEN_FIRST
        return template.format(app=app, n=n)
    return None


def build_dynamic_variables(vault: Vault, trigger: Trigger, now: datetime) -> dict[str, str]:
    today = now.date()
    return {
        "now": f"{now:%A %Y-%m-%d %H:%M}",
        "trigger": describe_trigger(trigger, vault, now),
        "profile": _clip(vault.read_profile()),
        "open_commitments": _clip("\n".join(_open_commitment_lines(vault))),
        "today": _clip(vault.read_daily(today)),
        "yesterday": _clip(vault.read_daily(today - timedelta(days=1))),
    }
