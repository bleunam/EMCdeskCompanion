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

## Run the brain

```bash
python -m brain --text                                  # one typed conversation, no audio
python -m brain --text --trigger app_open --app Instagram  # logs a Instagram open, robot opens with it
python -m brain --text --trigger evening                # evening review in text
python -m brain                                         # the robot: Enter or the button = talk
python -m brain --no-body                               # same, FakeBody even if BODY_PORT is set
python -m brain --trigger morning                       # robot mode, starts with the morning briefing
```

Text mode ends on `/quit`, end of input, or when the agent hangs up. It needs the agent's **Text only** override enabled (Security → Overrides): the brain sends `{"conversation": {"text_only": true}}` because the SDK's own top-level flag is ignored by the server, and without it typed lines get no answer and TTS minutes are spent.

Robot mode prints `Ready. Enter = talk, m = morning, e = evening, i = Instagram opened. Events on :8765`. Type the letter, then Enter, to start that conversation (handy for the demo: `m`, then a few `i`/Enter talks, then `e`). It runs one conversation at a time and ends it when the robot hangs up, when you stay quiet for 20 s after its reply, or after 3 min. Then it prints `Ready` again. Ctrl-C quits.

## ElevenLabs agent

The agent is created once by hand in the ElevenLabs dashboard; after that, only the prompt changes, through `scripts/sync_agent.py`.

Source of truth in the repo:
- `agent/prompt.md`: base behaviour, with the six `{{variables}}` the brain fills in (`now`, `trigger`, `profile`, `open_commitments`, `today`, `yesterday`)
- `agent/personality.md`: the character, swappable
- `agent/tools.json`: the 9 client tools (names and parameter names must match `brain/tools.py`; `tests/test_agent_files.py` checks that)

### One-time dashboard setup

1. Create the agent. LLM: a fast Claude Haiku model. Voice: from the voice library (never a clone of a real person). Language: English.
2. First message: `Yeah? What's up.`
3. Tools: for each entry in `agent/tools.json`, add a **Client** tool with the same name, description, parameters and *Wait for response* (on for all except `set_mood`). Attach all 9. Enable the **End call** system tool. (Or run `python scripts/sync_tools.py`, below.)
4. Security → Overrides: enable **First message** (`agent.first_message`) and **Text only** (`conversation.text_only`).
5. Dynamic variables: add test placeholders for `now`, `trigger`, `profile`, `open_commitments`, `today`, `yesterday` so the dashboard test chat works.
6. Advanced: turn on **Disable first message interruptions**.
7. Copy the agent id into `.env` as `AGENT_ID`, then push the prompt:
   ```bash
   python scripts/sync_agent.py            # prints "Synced prompt (N chars)" and the attached tools
   python scripts/sync_agent.py --dry-run  # just print the prompt
   ```

The sync re-sends the agent's current `tool_ids` with the prompt and checks afterwards that the 9 client tools and End call are still attached (it exits with a warning if not).

When `agent/tools.json` changes (a new tool, a new description), push it with `python scripts/sync_tools.py` (`--dry-run` first): it updates the attached tools by name, creates and attaches missing ones, and gives End call its description.

Values used (set up on 2026-12-05 through the ElevenLabs MCP server instead of by hand; same settings as the steps above):
- Agent: `EMC Desk Companion`, `AGENT_ID=agent_4701m91ys1nke438bdybdexw0mn4` (in Manuel's ElevenLabs workspace; an API key from that workspace is needed to use it)
- LLM: `claude-haiku-5-5`, reasoning effort `low` (was `none`; with `none` it sometimes spoke its reasoning out loud before its real line, 2026-12-06; `low` adds about 1 s to the first reply of a turn; `minimal` is not supported for this model)
- Tools: every client tool has `pre_tool_speech: off` (in `agent/tools.json`), so the robot never speaks before a save and then again after it
- Voice: library voice "Wyman - Conversational, Relaxed, Podcast" (`OF8aycveTXJGiYWzf5IN`), TTS `eleven_v4_turbo`, chosen 2026-12-05 for the tough-coach personality (replaced the workspace default `cjVigY5qzO86Huf0OWal`)
- Tools: the 9 client tools from `agent/tools.json` + End call (`log_briefing` and `reschedule_commitment` added 2026-12-05 with `sync_tools.py`); overrides `first_message` and `text_only` enabled; first-message interruptions disabled
- First sync kept the 7 tools and End call attached: yes (2026-12-05, `Synced prompt (5446 chars)`, `Client tools attached: 7 | system tools: end_call`)

## Events: iPhone Shortcut and manual triggers

The brain listens on `0.0.0.0:8765` (`HTTP_PORT`). Laptop and iPhones must be on the same network (the demo phone's hotspot).

| Request | Effect |
|---|---|
| `POST /event` `{"type": "app_open", "app": "Instagram"}` | Logs `Opened Instagram` under `## Phone`; starts a conversation unless one is running or the cooldown (`EVENT_COOLDOWN_MIN`, `0` = off) hasn't passed. Replies `{"logged": true, "count": n, "triggered": bool}` |
| `POST /trigger/{morning,evening,talk}` | Starts that conversation now. Replies `{"triggered": bool}` |
| `GET /health` | `ok` |

Without a phone (also the stage fallback):

```bash
python scripts/fake_events.py Instagram              # one app-open event
curl -X POST localhost:8765/trigger/evening       # skip waiting for 20:00
```

### iPhone Shortcut (once per phone)

1. Find the laptop's IP: `ipconfig getifaddr en0`.
2. On the iPhone: **Shortcuts → Automation → New Automation → App**. Pick **Instagram**, choose **Is Opened**, and **Run Immediately** (not "Ask Before Running"). Next.
3. **New Blank Automation → Add Action → Get Contents of URL**:
   - URL: `http://<laptop-ip>:8765/event`
   - Show More → Method: **POST**
   - Request Body: **JSON**; add a Text field `type` = `app_open` and a Text field `app` = `Instagram`.
4. Save. Open Instagram: the brain's terminal shows the POST and today's daily note gets `- HH:MM Opened Instagram` under `## Phone`.

If nothing arrives, check that the phone and laptop are on the same hotspot, the macOS firewall allows incoming connections for Python, and `curl http://<laptop-ip>:8765/health` works from another device. (Not verified on a real phone yet.)

Morning (`MORNING_TIME`, default 08:30) and evening (`EVENING_TIME`, default 20:00) briefings start by themselves once per day, only in the 10 minutes after their time; if the robot wasn't running then, that briefing is skipped (start it by hand with `m` / `e`).

## Demo vault

`vault_seed/` holds the demo history: `Me.md`, `Commitments.md` (2 done, 2 open, one overdue), `Projects/Robot arm.md` and three daily notes with logs and Instagram opens. Set `VAULT_PATH` in `.env` to a folder used only for the demo, then:

```bash
python scripts/reset_vault.py          # shows the target, asks y/N
python scripts/reset_vault.py --yes    # before a rehearsal or the demo
```

It deletes everything in `VAULT_PATH` except `.obsidian/` and copies the seed in. Dates are shifted automatically so the three daily notes are the three days before today (or before `--as-of YYYY-MM-DD`) and today's note starts empty; no renaming by hand. It refuses `/`, your home folder, the repo and any git repository.
