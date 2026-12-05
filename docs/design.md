# EMC Desk Companion: Design

Status: draft for team review · 2026-12-05 · Hackathon Karlsruhe (≈40 h)

## 1. What we're building and why

A small desk robot you talk to during the day. It does two jobs:

1. **Second brain.** It turns what you say into a tidy Obsidian vault: a daily log, things you committed to, and (later) notes about people, projects and ideas.
2. **Accountability coach.** It remembers what you said you'd do, notices what you actually did (e.g. you opened TikTok four times), and calls you out on it. It starts conversations on its own (morning plan, evening review, phone events), not only when spoken to.

Personality (tough coach vs. cute) is **not decided yet**. The design keeps it in one swappable file.

**Judging criteria for our track:** relevance, interaction & usefulness, functionality, creativity, execution. Demo: 5 minutes + questions.
→ The demo centrepiece is the robot **starting a conversation by itself** because of something you did on your phone, and the Obsidian graph filling up live on screen.

### Goals
- A real, working second brain: what you say ends up as clean Markdown in Obsidian.
- Conversations started by events (phone app opened, morning/evening briefing) and by a button / key press.
- A body that reacts: OLED face mood + two servo gestures.
- Uses ElevenLabs (sponsor prize) as the voice + conversation engine.

### Non-goals (for this hackathon)
- Real iPhone Screen Time data (no public API). We use events the phone sends + mocked history.
- Running the brain on the robot itself. Laptop runs the brain; no mic is available for the robot.
- Wake word. Only if a mic frees up and everything else works.
- Semantic / embedding search. Keyword search is enough for a demo-sized vault.

### Anti-goals (would make it a failure even if it "works")
- A voice notepad that just transcribes. It must decide what matters and push back.
- A vault full of junk or duplicate notes. Saving garbage kills the second-brain idea.
- Roasting the *person* (body, mental health, identity). It roasts excuses only, and has a "I'm actually struggling" escape hatch into support mode.
- Cloning a real person's voice or using a real person's name for the character.

## 2. Constraints

- **Time:** ~40 h total, two software devs (Manuel + one), one electronics person doing wiring.
- **Hardware:** no microphone except the laptop's (or an iPhone used as the Mac's mic via Continuity). ESP32 available for the body. A Pi 5 exists but is not used (see Approaches).
- **Phones:** iPhones only → events via the Shortcuts app.
- **ElevenLabs:** Creator plan for the month. Agent conversations consume plan minutes, so test the logic in text first.
- **Network:** venue WiFi may block device-to-device traffic. Laptop + iPhones join one phone's hotspot.
- **Language:** English everywhere (speech, prompts, vault).

## 3. Approaches considered

### Voice / conversation engine
| Option | Trade-off | Decision |
|---|---|---|
| **A. ElevenLabs Agents** (hosted STT + LLM + TTS + turn-taking), our vault actions run locally as *client tools* in Python | Fastest path to a natural conversation; sponsor's flagship product. Less control; needs internet. | **Chosen** |
| B. DIY pipeline: ElevenLabs STT → Claude/GPT with tools → ElevenLabs TTS | Full control, easy step-by-step debugging. 6+ extra hours, more latency, turn-taking is ours to solve. | Rejected for time |

### Where the brain runs / what drives the body
| Option | Trade-off | Decision |
|---|---|---|
| **Brain on laptop, ESP32 body over USB serial** | Laptop has the only mic. ESP32 boots instantly, hardware PWM for servos, ready-made OLED eye libraries. USB serial needs no WiFi. | **Chosen** |
| Brain on Pi 5 | Cooler, standalone. But no mic for the Pi, Linux audio setup, and Pi 5 servo PWM is awkward (new GPIO chip breaks many libraries). | Rejected for now |
| Pi 5 as body only | Overkill and slower to set up than an ESP32 for an OLED + two servos. | Rejected |

### Echo (robot hears itself through the laptop mic)
| Option | Decision |
|---|---|
| **Half-duplex: mute the mic while the robot is speaking** | **Chosen.** Works with any mic. Cost: you can't interrupt the robot mid-sentence. |
| Rely on headphones | Not possible in a demo where the robot speaks out loud. |

## 4. Architecture

```
 iPhone (Shortcuts)                     Laptop: `python -m brain`                         ESP32 body
 ─────────────────                      ────────────────────────────────────              ──────────
 "TikTok opened" ──HTTP POST──▶  Event server (FastAPI, :8765) ─┐                          OLED face
                                 Scheduler (morning/evening)  ──┤                          2 servos
 Keyboard (Enter = talk) ───────────────────────────────────────┼─▶ Trigger queue          button
 ESP32 button ("BTN") ──────────────── serial ──────────────────┘        │
                                                                         ▼
                                                                 Controller (1 conversation at a time)
                                                                   │  build context from vault
                                                                   │  start ElevenLabs Conversation
                                                                   ▼
            ElevenLabs Agent (cloud) ◀── websocket ──▶ Conversation + half-duplex audio (laptop mic/speaker)
               STT · LLM · TTS                              │ client tool calls
                                                            ▼
                                                     Vault tools ──▶ Obsidian vault folder (Markdown)
                                                     Body tools  ──── serial "FACE angry" ──────────▶ ESP32
```

One Python process, a few threads:
- **Main thread / controller:** takes triggers from a queue. If idle, it builds the context, starts one ElevenLabs conversation, waits until it ends, returns to idle. Triggers that arrive during a conversation are logged and dropped (except they're still written to the vault).
- **Event server thread:** FastAPI + uvicorn.
- **Scheduler thread:** fires morning/evening briefings at configured times.
- **Serial reader thread:** reads `BTN` from the ESP32.
- **Keyboard thread:** Enter = talk (dev and fallback).

## 5. Components

### 5.1 Vault (`brain/vault.py`): plain file operations, no AI
The vault is a folder of Markdown files. Obsidian picks up changes live; no plugin or API.

```
<VAULT_PATH>/
  Me.md               # profile: goals, habits to build, things to call out. Always in context.
  Commitments.md      # Obsidian task list of promises, with ids
  Daily/2026-12-05.md # one per day
  People/ Projects/ Ideas/   # nice-to-have, phase 2
```

Daily note format:
```markdown
# Saturday 2026-12-05

## Log
- 09:12 Plans to finish the vault tools before lunch.
- 13:40 Call with Thomas about the arm: servo too weak. See [[Robot arm]].

## Phone
- 10:03 Opened TikTok
- 10:41 Opened TikTok

## Briefings
- 08:30 Morning: committed to 3 things.
```

Commitments format (Obsidian-native task + block id, so it can be referenced and ticked):
```markdown
- [ ] Order a bigger servo (due 2026-12-06) ^c3
- [x] Finish vault tools (due 2026-12-05) ^c2
```

Rules:
- All paths are resolved inside `VAULT_PATH`; anything escaping it is refused.
- Writes are append-only or targeted line edits; never rewrite a whole file the AI didn't create.
- File names are sanitised (no `/`, `:`, etc.); accents and spaces are fine.
- Timestamps use local time.
- Today's daily note is created from the template (heading + empty `## Log`, `## Phone`, `## Briefings`) on first write.
- One `threading.Lock` guards all writes: tool calls (SDK thread pool) and phone events (HTTP thread) can arrive at the same time.
- Phone-open counts ("4th time today") are computed from today's `## Phone` section, so the vault is the only state.

### 5.2 Tools the agent can call (`brain/tools.py`)
Registered as ElevenLabs **client tools** (they run in our Python process). Each tool must also be declared in the ElevenLabs agent with the **same name and parameter names**, `type: client`. Schemas live in `agent/tools.json`. Tool handlers receive one `dict` of parameters, return a short string, and never raise (an exception's text could be read aloud).

| Tool | Params | Does | Wait for response |
|---|---|---|---|
| `log_to_daily` | `text` | Append `- HH:MM text` under `## Log` of today. Small things, saved without asking. | yes |
| `log_briefing` | `text` | Append `- HH:MM text` under `## Briefings` of today: one line per morning/evening briefing. | yes |
| `add_commitment` | `text`, `due` (YYYY-MM-DD) | Append to `Commitments.md`, returns id. Ask first. | yes |
| `complete_commitment` | `id` | Tick `- [ ]` → `- [x]`. | yes |
| `reschedule_commitment` | `id`, `due` (YYYY-MM-DD) | Move an open commitment to a new due date instead of adding a copy. | yes |
| `search_notes` | `query` | Keyword search, top 5 files with a snippet. | yes |
| `read_note` | `path` | Return the note (truncated ~4000 chars). | yes |
| `update_profile` | `text` | Append to `Me.md`. Ask first. | yes |
| `set_mood` | `mood` | Send face mood to the body. | no |
| `write_note` *(phase 2)* | `title`, `kind`, `content` | Create or append `People/`, `Projects/`, `Ideas/` note with `[[links]]`. | yes |

Plus ElevenLabs' built-in **end call** system tool, so the agent can hang up after a goodbye.

**Save policy (from the team):** small things are saved automatically (daily log); big things (new commitments, profile changes, new notes) are proposed and confirmed first.

### 5.3 Context (`brain/context.py`)
At the start of each conversation, the brain passes **dynamic variables** (all plain strings, referenced as `{{name}}` in the agent prompt):

| Variable | Content |
|---|---|
| `now` | "Saturday 2026-12-05 18:30" |
| `trigger` | Why this conversation started, e.g. "User pressed the button", "Evening briefing", "Phone event: TikTok opened (4th time today)" |
| `profile` | `Me.md` (truncated) |
| `open_commitments` | Unticked lines of `Commitments.md` |
| `today` | Today's daily note (truncated) |
| `yesterday` | Yesterday's daily note (truncated) |

For event-started conversations the brain also overrides the agent's **first message** so the robot opens with the event ("Fourth TikTok today. What happened to the servo order?"). The first message is generated from a template per trigger type, using the counts above. Overrides must be enabled in the agent's **Security** tab (`agent.first_message`).

### 5.4 Agent (`agent/`)
- `agent/prompt.md`: base behaviour (role, save policy, tool usage rules, safety rules, how to use the context variables).
- `agent/personality.md`: the character (voice, tone, catchphrases). Swappable; decided later.
- `agent/tools.json`: client tool schemas, the source of truth for dashboard setup.
- `scripts/sync_agent.py`: concatenates prompt + personality and pushes it with `client.conversational_ai.agents.update(agent_id=…, conversation_config={"agent": {"prompt": {"prompt": …}}})`. The agent, its voice, LLM and tools are created once by hand in the dashboard.
- LLM: a fast model with good tool use (start with a Claude Haiku model in the agent's LLM dropdown; switch if tool use is poor).
- Voice: from the ElevenLabs voice library or designed. Never a clone of a real person.

### 5.5 Voice runtime (`brain/voice.py`, `brain/audio.py`)
- One `Conversation` object per conversation (they're single-use). `requires_auth=True` with the API key.
- `HalfDuplexAudio`, a subclass of the SDK's `DefaultAudioInterface` (16 kHz, 16-bit mono PCM):
  - `output(audio)`: extends a `speaking_until` deadline by `len(audio) / 32000` s (+0.4 s tail), then queues audio as normal.
  - The wrapped mic callback sends **silence of the same length** instead of mic audio while `now < speaking_until`.
  - Speaking state changes are reported to the body (`FACE talking` / back to previous mood).
  - The SDK has no "agent finished speaking" event, so the deadline estimate is the mechanism. Verify on the laptop and tune the tail.
- A conversation ends when the agent calls end call, when the user says nothing for the agent's silence timeout, or after a hard cap (3 min) enforced by the controller.
- **Text mode** (`python -m brain --text`): starts the conversation with no audio interface (the SDK then runs text-only) and sends typed lines with `send_user_message`. Same tools, same prompt, no voice minutes spent on TTS. The SDK's text-only flag placement is inconsistent with its docs. If text mode misbehaves, also set `conversation_config_override = {"conversation": {"text_only": True}}` (needs that override enabled).

### 5.6 Events (`brain/events.py`)
HTTP on `0.0.0.0:8765`:
| Endpoint | Body | Effect |
|---|---|---|
| `POST /event` | `{"type": "app_open", "app": "TikTok"}` | Log `- HH:MM Opened TikTok` under `## Phone`. If the cooldown has passed (default 10 min, `0` in demo mode), queue a conversation trigger. |
| `POST /trigger/{kind}` | – | `kind` = `morning`, `evening`, `talk`. Manual trigger, used in the demo so we don't wait for 20:00. |
| `GET /health` | – | `ok` |

The iPhone automation: Shortcuts → Automation → *App* → TikTok *Is Opened* → *Run Immediately* → *Get Contents of URL* `http://<laptop-ip>:8765/event`, method POST, JSON body. Laptop and phone on the same hotspot.

Scheduler: `MORNING_TIME` / `EVENING_TIME` from config (e.g. 08:30 / 20:00), each fires once per day.

Briefings:
- **Morning:** ask for today's top 3, save them as commitments due today (after confirming).
- **Evening:** go through today's open commitments + the phone log, tick what was done, call out what wasn't and the excuses.

### 5.7 Body (`brain/body.py` + `firmware/esp32_body/`)
USB serial, 115200 baud, newline-terminated ASCII.

Laptop → ESP32:
| Command | Values |
|---|---|
| `FACE <mood>` | `neutral`, `happy`, `angry`, `sad`, `tired`, `listening`, `thinking`, `talking` |
| `MOVE <gesture>` | `wave`, `nod`, `shake`, `flex`, `rest` |
| `TALK <1\|0>` | talking bounce on top of the current face; any `FACE` line turns it off |

ESP32 → laptop: `READY` on boot, `BTN` on button press.

- `body.py` exposes `Body.face(mood)`, `Body.move(gesture)` and a callback for `BTN`. If `BODY_PORT` is unset or the board is missing, a `FakeBody` prints the commands, so the brain always runs without hardware.
- The brain sets faces itself: `listening` when a conversation starts, `talking` while audio plays, `neutral` when idle. The agent adds emotion through `set_mood`; that mood stays on screen while the robot talks (`TALK 1`/`TALK 0` adds the bounce) until the agent sets `neutral` (`ConversationFace` in `voice.py`); gestures follow moods (angry → shake, happy → nod/wave, flex on a streak).
- Firmware: Arduino. OLED eyes via a ready-made library (FluxGarage RoboEyes for SSD1306 OLEDs supports moods; check it fits our display), servos via `ESP32Servo`. **Servos powered from a separate 5 V supply with a common ground**, otherwise the ESP32 browns out.

### 5.8 Config
`.env` (never committed; `.env.example` is):
```
ELEVENLABS_API_KEY=
AGENT_ID=
VAULT_PATH=/Users/<you>/Documents/Hackathon/CompanionVault
BODY_PORT=            # e.g. /dev/cu.usbserial-0001; empty = FakeBody
HTTP_PORT=8765
MORNING_TIME=08:30
EVENING_TIME=20:00
EVENT_COOLDOWN_MIN=10 # 0 in demo mode
```

### 5.9 Demo vault
`vault_seed/` (committed) holds a believable 3-day history: `Me.md`, `Commitments.md` with a couple of broken promises, daily notes with phone logs. `scripts/reset_vault.py` copies it to `VAULT_PATH`. Run it before every rehearsal and before the real demo. Obsidian opens `VAULT_PATH` as a vault with graph view.

## 6. Repo and workflow

```
EMCdeskCompanion/
  brain/            __main__.py, config.py, vault.py, context.py, tools.py,
                    audio.py, voice.py, controller.py, events.py, scheduler.py, body.py
  agent/            prompt.md, personality.md, tools.json
  firmware/esp32_body/esp32_body.ino
  scripts/          sync_agent.py, reset_vault.py, fake_events.py
  vault_seed/
  tests/            test_vault.py, test_context.py
  docs/             design.md, plan.md
  requirements.txt  .env.example  .gitignore  README.md
```

- Python 3.12 (`brew install python@3.12 portaudio`), a `.venv`, `requirements.txt`.
- **Git:** `main` must always run. Work on short-lived branches (`feat/vault-tools`, `feat/half-duplex-audio`), merge into `main` several times a day. Firmware lives in `firmware/` on the same branches. The existing long-lived `software` / `hardware` branches aren't needed; long-lived branches drift and turn into a painful merge at hour 35.
- Unit tests for `vault.py` and `context.py` (pure functions on a temp folder). Voice, events and body are checked by hand with a short checklist.

## 7. Risks and fallbacks
| Risk | Fallback |
|---|---|
| Venue internet drops (ElevenLabs is cloud) | Phone hotspot; a pre-recorded backup video of the full demo. |
| Echo / self-interruption | Half-duplex; tune tail; move speaker away from mic; iPhone as Continuity mic near the user. |
| Agent saves junk / misses commitments | Confirmation for big saves; prompt iteration in text mode; seeded vault. |
| ESP32 not ready | `FakeBody`; demo still works with face shown in terminal. |
| Shortcut doesn't fire on stage | `scripts/fake_events.py` / `POST /event` from the laptop. |
| Plan minutes run out | Text mode for logic testing; keep voice tests short. |

## 8. Left to the builders
- Exact prompt wording and personality (personality decided by the team later).
- Search ranking details, truncation lengths.
- Which LLM in the ElevenLabs dropdown (start fast, upgrade if tool calls are unreliable).
- Face animations and gesture choreography on the ESP32.
