"""Settings from .env (see .env.example)."""
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from dotenv import load_dotenv

REQUIRED = ("ELEVENLABS_API_KEY", "AGENT_ID", "VAULT_PATH")


@dataclass(frozen=True)
class Config:
    elevenlabs_api_key: str
    agent_id: str
    vault_path: Path
    body_port: str | None
    http_port: int = 8765
    morning_time: time = time(8, 30)
    evening_time: time = time(20, 0)
    event_cooldown_min: int = 10


def _parse_time(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Build a Config from `env`, or from .env + the process environment when env is None."""
    if env is None:
        load_dotenv()
        env = os.environ
    values = {key: str(val).strip() for key, val in env.items()}

    missing = [key for key in REQUIRED if not values.get(key)]
    if missing:
        raise ValueError(f"Missing setting(s) in .env: {', '.join(missing)}")

    defaults = Config("", "", Path("."), None)
    return Config(
        elevenlabs_api_key=values["ELEVENLABS_API_KEY"],
        agent_id=values["AGENT_ID"],
        vault_path=Path(values["VAULT_PATH"]).expanduser(),
        body_port=values.get("BODY_PORT") or None,
        http_port=int(values.get("HTTP_PORT") or defaults.http_port),
        morning_time=_parse_time(values["MORNING_TIME"]) if values.get("MORNING_TIME") else defaults.morning_time,
        evening_time=_parse_time(values["EVENING_TIME"]) if values.get("EVENING_TIME") else defaults.evening_time,
        event_cooldown_min=int(values.get("EVENT_COOLDOWN_MIN") or defaults.event_cooldown_min),
    )
