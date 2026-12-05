# EMCdeskCompanion

Hackathon Karlsruhe: a desk companion robot that keeps your Obsidian second brain and holds you accountable.

- Design: [docs/design.md](docs/design.md)
- Build plan and task split: [docs/plan.md](docs/plan.md)

## Setup (macOS)

```bash
brew install python@3.12 portaudio
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in keys
```

Run the tests:

```bash
pytest -v
```

## ElevenLabs agent

The agent is created once by hand in the ElevenLabs dashboard; after that, only the prompt changes, through `scripts/sync_agent.py`.

Source of truth in the repo:
- `agent/prompt.md`: base behaviour, with the six `{{variables}}` the brain fills in (`now`, `trigger`, `profile`, `open_commitments`, `today`, `yesterday`)
- `agent/personality.md`: the character, swappable
- `agent/tools.json`: the 7 client tools (names and parameter names must match `brain/tools.py`; `tests/test_agent_files.py` checks that)

### One-time dashboard setup

1. Create the agent. LLM: a fast Claude Haiku model. Voice: from the voice library (never a clone of a real person). Language: English.
2. First message: `Yeah? What's up.`
3. Tools: for each entry in `agent/tools.json`, add a **Client** tool with the same name, description, parameters and *Wait for response* (on for all except `set_mood`). Attach all 7. Enable the **End call** system tool.
4. Security → Overrides: enable **First message** (`agent.first_message`) and **Text only** (`conversation.text_only`).
5. Dynamic variables: add test placeholders for `now`, `trigger`, `profile`, `open_commitments`, `today`, `yesterday` so the dashboard test chat works.
6. Advanced: turn on **Disable first message interruptions**.
7. Copy the agent id into `.env` as `AGENT_ID`, then push the prompt:
   ```bash
   python scripts/sync_agent.py            # prints "Synced prompt (N chars)" and the attached tools
   python scripts/sync_agent.py --dry-run  # just print the prompt
   ```

The sync re-sends the agent's current `tool_ids` with the prompt and checks afterwards that the 7 client tools and End call are still attached (it exits with a warning if not).

Values used (set up on 2026-12-05 through the ElevenLabs MCP server instead of by hand; same settings as the steps above):
- Agent: `EMC Desk Companion`, `AGENT_ID=agent_4701m91ys1nke438bdybdexw0mn4` (in Manuel's ElevenLabs workspace; an API key from that workspace is needed to use it)
- LLM: `claude-haiku-5-5`, reasoning effort `none`
- Voice: the workspace default agent voice (`cjVigY5qzO86Huf0OWal`), to be replaced once the personality is decided
- Tools: the 7 client tools from `agent/tools.json` + End call; overrides `first_message` and `text_only` enabled; first-message interruptions disabled
- First sync kept the 7 tools and End call attached: yes (2026-12-05, `Synced prompt (5446 chars)`, `Client tools attached: 7 | system tools: end_call`)
