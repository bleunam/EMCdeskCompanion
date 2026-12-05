"""Push agent/prompt.md + agent/personality.md to the ElevenLabs agent.

Usage:
    python scripts/sync_agent.py            # update the agent named by AGENT_ID in .env
    python scripts/sync_agent.py --dry-run  # print the prompt, call nothing

The agent, its voice, LLM and tools are created once by hand in the dashboard
(see README). This script only replaces the system prompt. It re-sends the
agent's current tool_ids with the prompt so an update can never detach the tools,
and checks afterwards that the tools and the end call tool are still attached.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENT_DIR = ROOT / "agent"


def build_prompt(agent_dir: Path = AGENT_DIR) -> str:
    prompt = (agent_dir / "prompt.md").read_text(encoding="utf-8").strip()
    personality = (agent_dir / "personality.md").read_text(encoding="utf-8").strip()
    return prompt + "\n\n## Personality\n" + personality + "\n"


def _attached(agent) -> tuple[list[str], list[str]]:
    """(tool_ids, names of enabled built-in system tools) of a fetched agent."""
    prompt = agent.conversation_config.agent.prompt
    tool_ids = list(prompt.tool_ids or [])
    built_in = prompt.built_in_tools
    names = []
    if built_in is not None:
        names = [name for name, cfg in built_in.model_dump().items() if cfg]
    return tool_ids, names


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the prompt and exit")
    args = parser.parse_args(argv)

    prompt = build_prompt()
    if args.dry_run:
        print(prompt)
        print(f"(dry run, {len(prompt)} chars)")
        return 0

    from dotenv import load_dotenv
    from elevenlabs.client import ElevenLabs

    load_dotenv(ROOT / ".env")
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    agent_id = os.environ.get("AGENT_ID", "").strip()
    missing = [k for k, v in (("ELEVENLABS_API_KEY", api_key), ("AGENT_ID", agent_id)) if not v]
    if missing:
        print(f"Missing in .env: {', '.join(missing)}", file=sys.stderr)
        return 1

    agents = ElevenLabs(api_key=api_key).conversational_ai.agents
    before_ids, before_builtin = _attached(agents.get(agent_id=agent_id))

    prompt_config: dict = {"prompt": prompt}
    if before_ids:
        prompt_config["tool_ids"] = before_ids
    agents.update(agent_id=agent_id, conversation_config={"agent": {"prompt": prompt_config}})

    after_ids, after_builtin = _attached(agents.get(agent_id=agent_id))
    print(f"Synced prompt ({len(prompt)} chars)")
    print(f"Client tools attached: {len(after_ids)} | system tools: {', '.join(after_builtin) or 'none'}")
    if set(after_ids) != set(before_ids) or set(after_builtin) != set(before_builtin):
        print(
            f"WARNING: attached tools changed: tool_ids {len(before_ids)} -> {len(after_ids)}, "
            f"system tools {before_builtin} -> {after_builtin}. Check the dashboard.",
            file=sys.stderr,
        )
        return 2
    if len(after_ids) < 9 or "end_call" not in after_builtin:
        print("Note: expected 9 client tools and the end_call system tool; finish the dashboard setup.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
