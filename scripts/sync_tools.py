"""Make the ElevenLabs agent's client tools match agent/tools.json.

Usage:
    python scripts/sync_tools.py            # update/create tools, attach them, describe end_call
    python scripts/sync_tools.py --dry-run  # only print what would change

Tools already attached to the agent are matched by name and updated in place; tools missing from
the agent are created and attached. Tools attached but not in tools.json are left alone (reported).
The end_call system tool gets a description that ties it to the goodbye line.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS_JSON = ROOT / "agent" / "tools.json"
END_CALL_DESCRIPTION = (
    "Hang up. Call it in the same turn as every goodbye, 'talk later', or line that sends the user "
    "back to work, and whenever the user says bye. Saying goodbye without calling this leaves the call open."
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="print the plan and change nothing")
    args = parser.parse_args(argv)

    from dotenv import load_dotenv
    from elevenlabs.client import ElevenLabs
    from elevenlabs.types import ToolRequestModel

    load_dotenv(ROOT / ".env")
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    agent_id = os.environ.get("AGENT_ID", "").strip()
    if not api_key or not agent_id:
        print("Missing ELEVENLABS_API_KEY or AGENT_ID in .env", file=sys.stderr)
        return 1

    client = ElevenLabs(api_key=api_key).conversational_ai
    wanted = json.loads(TOOLS_JSON.read_text(encoding="utf-8"))
    agent = client.agents.get(agent_id=agent_id)
    prompt = agent.conversation_config.agent.prompt
    attached_ids = list(prompt.tool_ids or [])
    by_name = {client.tools.get(tool_id=tid).tool_config.name: tid for tid in attached_ids}

    ids: list[str] = []
    for tool in wanted:
        name = tool["name"]
        request = ToolRequestModel.model_validate({"tool_config": tool})
        if name in by_name:
            print(f"update  {name}")
            if not args.dry_run:
                client.tools.update(tool_id=by_name[name], request=request)
            ids.append(by_name[name])
        else:
            print(f"create  {name}")
            if not args.dry_run:
                ids.append(client.tools.create(request=request).id)
    extra = sorted(set(by_name) - {t["name"] for t in wanted})
    if extra:
        print(f"left attached, not in tools.json: {', '.join(extra)}")
        ids += [by_name[n] for n in extra]

    built_in = prompt.built_in_tools.model_dump() if prompt.built_in_tools else {}
    end_call = built_in.get("end_call")
    if not end_call:
        print("WARNING: end_call is not enabled on the agent; enable it in the dashboard.", file=sys.stderr)
    print("describe end_call")
    if args.dry_run:
        print("(dry run, nothing changed)")
        return 0

    prompt_config: dict = {"tool_ids": ids}
    if end_call:
        end_call["description"] = END_CALL_DESCRIPTION
        prompt_config["built_in_tools"] = {"end_call": end_call}
    client.agents.update(agent_id=agent_id, conversation_config={"agent": {"prompt": prompt_config}})

    after = client.agents.get(agent_id=agent_id).conversation_config.agent.prompt
    names = sorted(client.tools.get(tool_id=tid).tool_config.name for tid in after.tool_ids or [])
    print(f"Attached client tools ({len(names)}): {', '.join(names)}")
    missing = {t["name"] for t in wanted} - set(names)
    if missing:
        print(f"WARNING: not attached: {', '.join(sorted(missing))}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
