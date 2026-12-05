# Status recap (2026-12-05)

Track A (brain core, tasks A1–A6 of [plan.md](plan.md)) is done, merged into `main` and pushed. 102 tests pass. Nothing runs end to end yet: that needs Track B (the runtime, especially B5's `python -m brain`) and Track F (the ESP32 firmware).

## What was built

### A1 + A2: Vault (`brain/vault.py`)
The only code that touches the Obsidian vault. Thread-safe; refuses any path outside `VAULT_PATH`.
- **Daily notes** `Daily/YYYY-MM-DD.md` with `# Friday 2026-12-04` and `## Log`, `## Phone`, `## Briefings`; created on first write, missing sections recreated.
- **Log and phone log:** timestamped lines; `phone_opens(day)` counts app opens.
- **Commitments** in `Commitments.md`: `- [ ] text (due YYYY-MM-DD) ^c3`; add, list open, complete by id.
- **Profile** in `Me.md`: facts saved as `- text (added YYYY-MM-DD)`.
- **Search and read:** keyword search over all notes; read one note (truncated when long).

### A3: Conversation context (`brain/context.py`)
- `build_dynamic_variables`: the six values the agent sees at the start of each conversation (`now`, `trigger`, `profile`, `open_commitments`, `today`, `yesterday`), each capped at about 3,000 characters.
- `first_message_for`: the robot's opening line per trigger (morning top three, evening review, "TikTok again, 4th time today", with its own wording for the first open).

### A4: The agent's 7 tools (`brain/tools.py`)
`log_to_daily`, `add_commitment`, `complete_commitment`, `search_notes`, `read_note`, `update_profile`, `set_mood` (the mood also triggers a gesture). They never raise: bad input returns an `Error: …` string the agent can correct.

### A5: ElevenLabs agent
- Agent "EMC Desk Companion" (`agent_4701m91ys1nke438bdybdexw0mn4`), Claude Haiku 5.5, workspace default voice for now.
- The 7 client tools and End call attached; first message and text-only overridable per conversation.
- `agent/prompt.md`: save small facts without asking, ask before saving a promise or profile fact, morning and evening briefings, push back on app opens, two short sentences max, drop the act if the user is having a rough day.
- `agent/personality.md`: placeholder coach, for the team to replace.
- `scripts/sync_agent.py` pushes prompt + personality and checks the tools are still attached (`--dry-run` only prints).
- Set up through the ElevenLabs MCP server; the values are in the README.

### A6: Demo vault
- `vault_seed/`: profile (ship the robot, gym 3×/week, less TikTok), 4 commitments (2 done, 2 open, "order the servo" overdue), `Projects/Robot arm.md`, three daily notes with logs, excuses and 2–5 TikTok opens a day, all linked with `[[links]]`.
- `scripts/reset_vault.py`: wipes `VAULT_PATH` (keeps `.obsidian/`), copies the seed in, shifts dates so the history ends yesterday. Asks y/N (`--yes` skips); refuses `/`, home, the repo and git repositories.
- Demo vault: `CompanionVault` next to the repo, set as `VAULT_PATH` in `.env`.

### Differences from the plan
- The reset script shifts dates automatically instead of renaming notes by hand.
- Extra seed note `Projects/Robot arm.md` for the graph.
- Extra opening line for the first app open (`APP_OPEN_FIRST_ONCE`).

## What works today

```bash
.venv/bin/python scripts/reset_vault.py --yes   # reset the demo vault
.venv/bin/python scripts/sync_agent.py          # push prompt/personality changes
.venv/bin/pytest -q                             # run the tests
```

- Try the personality in the ElevenLabs dashboard test chat (the tools won't write to the vault there; they only run on the laptop).
- Use `brain.vault.Vault` from Python to try ideas or prepare demo data.

## What's left

| Task | Runs on | What it adds |
|---|---|---|
| B1 Body | laptop (Python) | Sends `FACE`/`MOVE` lines to the ESP32 over USB serial, listens for `BTN`; `FakeBody` when nothing is plugged in |
| B2 Half-duplex audio | laptop | Mutes the mic while the robot speaks |
| B3 Controller | laptop | One conversation at a time, drops triggers while busy |
| B4 Events + scheduler | laptop + iPhone Shortcut | "TikTok opened" events, morning/evening briefings, `fake_events.py` |
| B5 `python -m brain` | laptop | Ties everything together: voice or `--text` mode, Enter or button to talk |
| F1 Firmware | ESP32 (Arduino) | Eyes on the OLED, servo gestures, button |
| C1–C3 | both | End-to-end run, prompt tuning (8 text scenarios), demo script and backup video |

### How B1 and F1 fit together
Track B is Python on the laptop. F1 is the Arduino sketch on the ESP32. They only meet at the USB serial line (115200 baud, one ASCII line per message):

| Direction | Line | Meaning |
|---|---|---|
| ESP32 → laptop | `READY` | Printed once in `setup()` |
| laptop → ESP32 | `FACE <mood>` | `neutral happy angry sad tired listening thinking talking` |
| laptop → ESP32 | `MOVE <gesture>` | `wave nod shake flex rest` (non-blocking) |
| laptop → ESP32 | `TALK <1\|0>` | Talking bounce on top of the agent's mood; any `FACE` line turns it off |
| ESP32 → laptop | `BTN` | Button pressed (debounced 50 ms) |

F1 can be built and tested on its own with the Arduino Serial Monitor (plan F1 step 3), before any Track B code exists. B1 can be built and tested with a fake serial object. They are joined in F1 step 4, once B5 exists.

## Next
1. B1–B5 (whoever is free), then C2 prompt tuning in text mode, which needs no hardware.
2. F1 in parallel, now that the wiring is done.
3. Replace the placeholder personality, pick a library voice (never a clone of a real person), sync.
4. Phase 2 only after C1 passes.
