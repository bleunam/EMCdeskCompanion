"""agent/ must match brain/tools.py exactly: the dashboard is set up from these files."""
import importlib.util
import json
import re
from datetime import datetime
from pathlib import Path

import pytest
from elevenlabs.types import ToolRequestModelToolConfig_Client

from brain.tools import TOOL_NAMES, make_handlers
from brain.vault import Vault

ROOT = Path(__file__).resolve().parent.parent
TOOLS = json.loads((ROOT / "agent" / "tools.json").read_text())
MOODS = ["neutral", "happy", "angry", "sad", "tired", "listening", "thinking", "talking"]
SAMPLE = {"text": "Order servo", "due": "2026-12-06", "id": "c1", "query": "servo", "path": "Me.md", "mood": "happy"}


class _Body:
    def __init__(self):
        self.log = []

    def face(self, mood):
        self.log.append(f"FACE {mood}")

    def move(self, gesture):
        self.log.append(f"MOVE {gesture}")

    def on_button(self, cb):
        pass

    def close(self):
        pass


def test_tool_names_match_handlers_in_order():
    assert tuple(t["name"] for t in TOOLS) == TOOL_NAMES


@pytest.mark.parametrize("tool", TOOLS, ids=lambda t: t["name"])
def test_tool_schema_is_valid_client_tool(tool):
    ToolRequestModelToolConfig_Client.model_validate(tool)
    assert tool["type"] == "client"
    assert tool["expects_response"] is (tool["name"] != "set_mood")
    # Our tools run locally in milliseconds. With "auto" the agent sometimes spoke before the call
    # and then again after the result: the same line twice (voice test 2026-12-06).
    assert tool["pre_tool_speech"] == "off"
    params = tool["parameters"]
    assert params["type"] == "object"
    assert set(params["required"]) == set(params["properties"])


def test_set_mood_enum_and_due_description():
    by_name = {t["name"]: t for t in TOOLS}
    assert by_name["set_mood"]["parameters"]["properties"]["mood"]["enum"] == MOODS
    due = by_name["add_commitment"]["parameters"]["properties"]["due"]["description"]
    assert "YYYY-MM-DD" in due and "{{now}}" in due


@pytest.mark.parametrize("tool", TOOLS, ids=lambda t: t["name"])
def test_handler_accepts_declared_params(tool, tmp_path):
    vault = Vault(tmp_path)
    vault.add_commitment("Order servo", datetime(2026, 12, 6).date())
    vault.append_profile("goal", datetime(2026, 12, 5))
    handler = make_handlers(vault, _Body(), clock=lambda: datetime(2026, 12, 5, 9, 0))[tool["name"]]
    params = {k: SAMPLE[k] for k in tool["parameters"]["properties"]}
    out = handler(params)
    assert not out.startswith("Error:"), out


def test_prompt_has_sections_in_order_and_all_variables():
    spec = importlib.util.spec_from_file_location("sync_agent", ROOT / "scripts" / "sync_agent.py")
    sync_agent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sync_agent)
    prompt = sync_agent.build_prompt()
    headings = re.findall(r"^# (\w[\w ]*)$", prompt, flags=re.M)
    assert headings == ["Role", "Rules", "Context", "Saving", "Briefings", "Phone events", "Speech", "Safety"]
    for var in ("now", "trigger", "profile", "open_commitments", "today", "yesterday"):
        assert "{{" + var + "}}" in prompt
    assert set(re.findall(r"\{\{(\w+)\}\}", prompt)) == {"now", "trigger", "profile", "open_commitments", "today", "yesterday"}
    assert "\n## Personality\n" in prompt
    for name in TOOL_NAMES:
        assert name in prompt, name
