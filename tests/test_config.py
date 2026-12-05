from datetime import time
from pathlib import Path

import pytest

from brain.config import load_config
from brain.triggers import Trigger


def test_load_config_parses_values():
    cfg = load_config({"ELEVENLABS_API_KEY": "k", "AGENT_ID": "a", "VAULT_PATH": "/tmp/v",
                       "BODY_PORT": "", "MORNING_TIME": "07:45", "EVENT_COOLDOWN_MIN": "0"})
    assert cfg.vault_path == Path("/tmp/v")
    assert cfg.body_port is None
    assert cfg.morning_time == time(7, 45)
    assert cfg.evening_time == time(20, 0)
    assert cfg.event_cooldown_min == 0
    assert cfg.http_port == 8765


def test_load_config_missing_key_names_it():
    with pytest.raises(ValueError, match="AGENT_ID"):
        load_config({"ELEVENLABS_API_KEY": "k", "VAULT_PATH": "/tmp/v"})


def test_load_config_ignores_inline_comment_style_values():
    # .env.example has "BODY_PORT=            # e.g. ..." style lines; python-dotenv strips
    # the comment, but a value passed directly must still be trimmed.
    cfg = load_config({"ELEVENLABS_API_KEY": "k", "AGENT_ID": "a", "VAULT_PATH": "/tmp/v",
                       "BODY_PORT": "  /dev/cu.usbserial-1  "})
    assert cfg.body_port == "/dev/cu.usbserial-1"


def test_trigger_defaults():
    assert Trigger("talk").app is None
    assert Trigger("app_open", "TikTok").app == "TikTok"
