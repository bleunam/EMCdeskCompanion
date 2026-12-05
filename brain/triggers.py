"""Why a conversation starts. Shared by the controller, events, scheduler and context."""
from dataclasses import dataclass
from typing import Literal

TriggerKind = Literal["talk", "morning", "evening", "app_open"]


@dataclass(frozen=True)
class Trigger:
    kind: TriggerKind
    app: str | None = None
