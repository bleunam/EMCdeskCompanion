# EMC Desk Companion: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A laptop-run Python "brain" that talks through an ElevenLabs agent, keeps an Obsidian vault as a second brain, starts conversations on phone events and briefings, and drives an ESP32 face/servo body.

**Architecture:** One Python process (`python -m brain`): vault tools run locally as ElevenLabs client tools; a controller runs one conversation at a time from a trigger queue fed by keyboard, HTTP events, a scheduler and the ESP32 button. The body is an ESP32 on USB serial; a `FakeBody` stands in when it's not plugged in.

**Tech Stack:** Python 3.12, `elevenlabs[pyaudio]`, FastAPI + uvicorn, pyserial, python-dotenv, pytest + httpx. Arduino (ESP32) with `ESP32Servo` and an SSD1306 eyes library.

**Spec:** `docs/design.md`

## Global Constraints
- Python 3.12; install with `brew install python@3.12 portaudio`; venv in `.venv/`.
- All vault paths resolve inside `VAULT_PATH`; anything escaping it is refused.
- Tool handlers take one `dict`, return a short `str`, **never raise**.
- Audio is 16 kHz, 16-bit mono PCM (32 000 bytes/s).
- HTTP server binds `0.0.0.0:8765` (from `HTTP_PORT`).
- Serial: 115200 baud, newline-terminated ASCII. Moods: `neutral happy angry sad tired listening thinking talking`. Gestures: `wave nod shake flex rest`.
- English everywhere. Never clone a real person's voice or use a real person's name.
- `.env` is never committed.
- Git: `main` always runs. Short-lived `feat/<name>` branches, merged into `main` as soon as the task's tests pass.

## Review Focus
1. **Agent sends bad tool params** (missing `text`, `due` = "tomorrow"): tool returns an `Error: …` string the agent can recover from; nothing crashes. *(Task A4 test)*
2. **Path escape** (`read_note` with `../../.ssh/id_rsa` or an absolute path): refused with an error string. *(Task A1 + A4 tests)*
3. **Vault hand-edited in Obsidian** (`## Phone` heading deleted, `Commitments.md` missing): appends recreate the section/file instead of crashing. *(Task A1 + A2 tests)*
4. **Event while a conversation is running / burst of events**: logged to the vault, not queued; cooldown blocks repeats. *(Task B3 + B4 tests)*
5. **ESP32 unplugged mid-run**: serial write errors are swallowed and logged; the brain keeps talking. *(Task B1 test)*

---

## Who does what

| Track | Owner | Tasks | Est. |
|---|---|---|---|
| 0: Skeleton | Manuel (first, ~45 min, then the teammate pulls) | 0 | 0.75 h |
| A: Brain core (vault, context, tools, agent) | **Manuel** | A1–A6 | ~7 h |
| B: Runtime (body, audio, conversation, controller, events) | **Teammate** | B1–B5 | ~7 h |
| F: ESP32 firmware | Teammate + electronics person, once wiring is done | F1 | ~3 h |
| C: Integration, prompt tuning, demo | Both | C1–C3 | ~6 h |

Owners are a starting point, not fixed: whoever is free picks up the next task whose inputs are merged. Put your name next to a task in the team chat before starting it so two people don't build the same thing.

**The contract between tracks** is the *Interfaces* block of each task. Track B can start immediately: until A3/A4 land, B stubs `build_dynamic_variables` / `make_handlers` with the signatures below.

Suggested order on the clock:
```
Manuel:   0 ─ A1 ─ A2 ─ A3 ─ A4 ─ A5(agent setup) ─ A6(seed) ─┐
Teammate:     B1 ─ B2(audio) ─ B3(controller) ─ B4(events) ─ B5(conversation) ─┤─ C1 ─ C2 ─ C3
Electronics: wiring ───────────────── F1 (with teammate) ─────────────────┘
```
B5 needs A3 + A4 + A5 merged. A5 (agent in the dashboard) is the first thing that costs ElevenLabs minutes.

---

## Task 0: Project skeleton and shared types

**Files:**
- Create: `requirements.txt`, `.gitignore`, `.env.example`, `README.md` (setup section), `brain/__init__.py`, `brain/config.py`, `brain/triggers.py`, `tests/__init__.py`, `tests/test_config.py`

**Interfaces:**
- Produces:
  - `brain.triggers.Trigger`: `@dataclass(frozen=True) class Trigger: kind: Literal["talk", "morning", "evening", "app_open"]; app: str | None = None`
  - `brain.config.Config`: frozen dataclass with `elevenlabs_api_key: str`, `agent_id: str`, `vault_path: Path`, `body_port: str | None`, `http_port: int = 8765`, `morning_time: time = time(8, 30)`, `evening_time: time = time(20, 0)`, `event_cooldown_min: int = 10`
  - `brain.config.load_config(env: Mapping[str, str] | None = None) -> Config`: reads `.env` via python-dotenv when `env` is None; empty `BODY_PORT` → `None`; raises `ValueError` naming the missing key when `ELEVENLABS_API_KEY`, `AGENT_ID` or `VAULT_PATH` is missing.

- [ ] **Step 1: Setup files.** `requirements.txt`: `elevenlabs[pyaudio]`, `fastapi`, `uvicorn`, `pyserial`, `python-dotenv`, `pytest`, `httpx`. `.gitignore`: `.venv/`, `.env`, `__pycache__/`, `.DS_Store`, `.pytest_cache/`. `.env.example`: the block from design §5.8. README: the 4 setup commands below.
  ```bash
  brew install python@3.12 portaudio
  python3.12 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  cp .env.example .env   # then fill in keys
  ```
- [ ] **Step 2: Failing tests** in `tests/test_config.py`:
  ```python
  def test_load_config_parses_values():
      cfg = load_config({"ELEVENLABS_API_KEY": "k", "AGENT_ID": "a", "VAULT_PATH": "/tmp/v",
                         "BODY_PORT": "", "MORNING_TIME": "07:45", "EVENT_COOLDOWN_MIN": "0"})
      assert cfg.vault_path == Path("/tmp/v")
      assert cfg.body_port is None
      assert cfg.morning_time == time(7, 45)
      assert cfg.evening_time == time(20, 0)
      assert cfg.event_cooldown_min == 0

  def test_load_config_missing_key_names_it():
      with pytest.raises(ValueError, match="AGENT_ID"):
          load_config({"ELEVENLABS_API_KEY": "k", "VAULT_PATH": "/tmp/v"})
  ```
- [ ] **Step 3:** `pytest tests/test_config.py -v` → FAIL (import error).
- [ ] **Step 4:** Implement `Trigger`, `Config`, `load_config`.
- [ ] **Step 5:** `pytest -v` → PASS.
- [ ] **Step 6: Commit and push to `main`** so the teammate can branch from it.
  ```bash
  git add -A && git commit -m "chore: project skeleton, config and trigger types" && git push
  ```

---

## Track A: Brain core (Manuel)

### Task A1: Vault, daily notes and phone log

**Files:** Create `brain/vault.py`, `tests/test_vault.py`

**Interfaces:**
- Produces (`brain.vault`):
  - `class VaultPathError(ValueError)`
  - `class Vault(root: Path)`; one `threading.Lock` guards every write method.
  - `resolve(rel: str) -> Path`: raises `VaultPathError` if absolute or resolving outside `root`.
  - `daily_path(d: date) -> Path` → `root / "Daily" / f"{d.isoformat()}.md"`
  - `ensure_daily(d: date) -> Path`: creates the note from the template if missing.
  - `append_to_section(d: date, section: str, line: str) -> None`: appends `line` as the last line of `## {section}`; recreates the section at the end of the file if missing.
  - `log(text: str, now: datetime) -> None` → `- HH:MM text` under `## Log`
  - `log_phone(app: str, now: datetime) -> int` → `- HH:MM Opened {app}` under `## Phone`; returns that app's open count today *after* logging.
  - `phone_opens(d: date, app: str | None = None) -> int`
  - `read_daily(d: date) -> str | None`: `None` if the note doesn't exist.

Template (exact):
```markdown
# {Weekday} {YYYY-MM-DD}

## Log

## Phone

## Briefings
```

- [ ] **Step 1: Failing tests** (`tmp_path` vault, fixed `NOW = datetime(2026, 12, 5, 9, 12)`):
  - `test_log_creates_daily_from_template`: after `log("Plan vault tools", NOW)`, the file starts with `# Saturday 2026-12-05` and the `## Log` section contains `- 09:12 Plan vault tools`.
  - `test_log_appends_in_order`: two logs → the second line comes after the first, both before `## Phone`.
  - `test_log_phone_counts_per_app`: TikTok, Instagram, TikTok → last call returns `2`; `phone_opens(d)` == `3`; `phone_opens(d, "TikTok")` == `2`.
  - `test_missing_section_is_recreated`: delete `## Phone` from the file by hand, then `log_phone("TikTok", NOW)` → file contains `## Phone` and the entry.
  - `test_resolve_refuses_escape`: `resolve("../x.md")` and `resolve("/etc/passwd")` raise `VaultPathError`; `resolve("Daily/a.md")` is inside root.
  - `test_read_daily_missing_returns_none`.
- [ ] **Step 2:** `pytest tests/test_vault.py -v` → FAIL.
- [ ] **Step 3:** Implement. Section lookup: find the line `## {section}`, insert before the next `## ` heading (or at EOF), skipping trailing blank lines.
- [ ] **Step 4:** `pytest tests/test_vault.py -v` → PASS.
- [ ] **Step 5:** Commit `feat: vault daily notes and phone log`, merge to `main`.

### Task A2: Commitments, profile, search, read

**Files:** Modify `brain/vault.py`; Test `tests/test_vault.py`

**Interfaces:**
- Produces (`brain.vault`):
  - `@dataclass class Commitment: id: str; text: str; due: str; done: bool`
  - `Vault.add_commitment(text: str, due: date) -> str`: appends `- [ ] {text} (due {YYYY-MM-DD}) ^c{n}` to `Commitments.md` (created with `# Commitments` if missing); `n` = max existing id + 1; returns `"c{n}"`.
  - `Vault.open_commitments() -> list[Commitment]`
  - `Vault.complete_commitment(cid: str) -> bool`: ticks the line; `False` if not found or already done.
  - `Vault.read_profile() -> str`: `""` if `Me.md` is missing.
  - `Vault.append_profile(text: str, now: datetime) -> None`: appends `- {text} (added YYYY-MM-DD)` to `Me.md`.
  - `@dataclass class SearchHit: path: str; snippet: str; score: int`
  - `Vault.search(query: str, limit: int = 5) -> list[SearchHit]`: case-insensitive; score = total occurrences of the query's words (≥3 letters) across the file; `path` relative to root; snippet = first matching line, ≤160 chars; ignores `.obsidian/`.
  - `Vault.read(rel: str, max_chars: int = 4000) -> str`: via `resolve`; truncated with `\n…(truncated)`.

- [ ] **Step 1: Failing tests:**
  - `test_add_commitment_ids_increment`: two adds → `"c1"`, `"c2"`; file line == `- [ ] Order servo (due 2026-12-06) ^c1`.
  - `test_add_commitment_creates_file`: no `Commitments.md` → created with `# Commitments` heading.
  - `test_complete_commitment`: `complete_commitment("c1")` → `True`, line starts `- [x]`, `open_commitments()` lacks c1; second call → `False`; `"c99"` → `False`.
  - `test_search_ranks_by_occurrences`: file A mentions "servo" 3×, file B 1× → A first; `.obsidian/x.md` never returned; empty/short query → `[]`.
  - `test_read_truncates_and_refuses_escape`: 5000-char file → ends with `…(truncated)`; `read("../x")` raises `VaultPathError`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. **Step 4:** Run → PASS.
- [ ] **Step 5:** Commit `feat: commitments, profile, search`, merge.

### Task A3: Context and first messages

**Files:** Create `brain/context.py`, `tests/test_context.py`

**Interfaces:**
- Consumes: `Vault` (A1, A2), `Trigger` (0)
- Produces (`brain.context`):
  - `build_dynamic_variables(vault: Vault, trigger: Trigger, now: datetime) -> dict[str, str]` with exactly the keys `now, trigger, profile, open_commitments, today, yesterday`. All values are non-empty strings (`"(nothing yet)"` when there's no data). `now` format: `"Saturday 2026-12-05 18:30"`. Each long value is truncated to 3000 chars.
  - `describe_trigger(trigger: Trigger, vault: Vault, now: datetime) -> str`: `talk` → `"The user started the conversation."`; `morning` → `"Morning briefing."`; `evening` → `"Evening review."`; `app_open` → `"Phone event: the user opened {app} ({n} times today)."`
  - `first_message_for(trigger: Trigger, vault: Vault, now: datetime) -> str | None`: `None` for `talk`; otherwise from the template constants at the top of the file (personality-neutral placeholders, the team rewrites them):
    ```python
    MORNING_FIRST = "Morning. What are the three things you're getting done today?"
    EVENING_FIRST = "Day's done. You had {n} open commitments. Let's go through them."
    APP_OPEN_FIRST = "{app} again? That's {n} times today. What are you supposed to be doing?"
    ```

- [ ] **Step 1: Failing tests:**
  - `test_dynamic_variables_keys_and_defaults`: empty vault → keys exactly as above, every value a non-empty `str`, `yesterday == "(nothing yet)"`.
  - `test_dynamic_variables_include_vault_data`: after a log today, a log yesterday and one open commitment → `today` contains today's line, `yesterday` contains yesterday's line, `open_commitments` contains `^c1`.
  - `test_app_open_trigger_counts`: two TikTok opens logged → `describe_trigger` contains `"TikTok"` and `"2 times"`; `first_message_for` == `"TikTok again? That's 2 times today. What are you supposed to be doing?"`.
  - `test_talk_has_no_first_message`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: conversation context and first messages`, merge.

### Task A4: Tool handlers

**Files:** Create `brain/tools.py`, `tests/test_tools.py`

**Interfaces:**
- Consumes: `Vault` (A1/A2), `Body` protocol (B1; use `FakeBody` in tests)
- Produces (`brain.tools`):
  - `TOOL_NAMES = ("log_to_daily", "add_commitment", "complete_commitment", "search_notes", "read_note", "update_profile", "set_mood")`
  - `make_handlers(vault: Vault, body: Body, clock: Callable[[], datetime] = datetime.now) -> dict[str, Callable[[dict], str]]`: one handler per name; params as in design §5.2. Every handler catches all exceptions and returns `"Error: …"`.
  - `build_client_tools(handlers: dict[str, Callable[[dict], str]]) -> ClientTools`: registers each with `ClientTools().register(name, fn)` (sync).
  - Success strings: `log_to_daily` → `"Saved to today's log."`; `add_commitment` → `"Saved commitment {id} due {due}."`; `complete_commitment` → `"Marked {id} done."` / `"Error: no open commitment {id}."`; `search_notes` → one line per hit `"{path}: {snippet}"` or `"No notes found."`; `set_mood` → `"ok"` and also calls `body.move` per `MOOD_GESTURE = {"angry": "shake", "happy": "nod", "sad": "rest"}`.

- [ ] **Step 1: Failing tests** (`FakeBody` from B1; if B1 isn't merged yet, a 5-line local fake with the same methods):
  - `test_log_to_daily_saves`: handler returns `"Saved to today's log."`, the vault's today note contains the text.
  - `test_add_commitment_bad_due_is_error_not_crash`: `{"text": "x", "due": "tomorrow"}` → result starts with `"Error:"` and mentions `YYYY-MM-DD`.
  - `test_missing_param_is_error`: `{}` for every tool except `set_mood` → each starts with `"Error:"`.
  - `test_read_note_escape_is_error`: `{"path": "../../etc/passwd"}` → starts with `"Error:"`.
  - `test_set_mood_drives_body`: `{"mood": "angry"}` → body log == `["FACE angry", "MOVE shake"]`.
  - `test_tool_call_id_is_ignored`: extra key `tool_call_id` doesn't break any handler (the SDK adds it).
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: agent tool handlers`, merge.

### Task A5: The ElevenLabs agent (prompt, tools, dashboard)

**Files:** Create `agent/prompt.md`, `agent/personality.md`, `agent/tools.json`, `scripts/sync_agent.py`

**Interfaces:**
- Consumes: `TOOL_NAMES` and param names from A4 (names must match **exactly**, case-sensitive)
- Produces: a configured agent whose id goes into `.env` as `AGENT_ID`

- [ ] **Step 1: `agent/tools.json`**: a list of 7 tool configs, each `{"type": "client", "name", "description", "expects_response", "parameters": {"type": "object", "properties", "required"}}`. `expects_response: true` for all except `set_mood`. `set_mood.mood` has an `enum` of the 8 moods. `add_commitment.due` description says "date as YYYY-MM-DD, computed from {{now}}".
- [ ] **Step 2: `agent/prompt.md`**, with these sections in this order:
  1. *Role*: desk companion, second brain + accountability.
  2. *Context*: the six `{{variables}}` under labelled headings.
  3. *Saving*: log small facts with `log_to_daily` without asking; **ask before** `add_commitment` / `update_profile`; never invent facts.
  4. *Briefings*: morning → get the top 3 and save each as a commitment due today after one confirmation; evening → walk open commitments + phone log, tick done ones, call out the rest.
  5. *Phone events*: open with the event, ask what they should be doing, log their answer.
  6. *Speech*: at most 2 short sentences per turn; one question at a time; use `set_mood` when the emotion changes; call end call after a goodbye.
  7. *Safety*: attack excuses, never the person; if the user says they're struggling, drop the act and be supportive.

  `agent/personality.md`: one paragraph placeholder ("Direct, high-energy coach…") that the team replaces later.
- [ ] **Step 3: Dashboard setup (once, write down each value in the README):**
  - Create the agent; LLM: a fast Claude Haiku model; voice from the voice library; language English.
  - First message (for button-started talks): "Yeah? What's up."
  - Tools: create the 7 client tools from `tools.json` and attach them; enable the **End call** system tool.
  - Security → Overrides: enable `agent.first_message` and `conversation.text_only`.
  - Dynamic variables: add test placeholders for the six variables so the dashboard test chat works.
  - Advanced: `disable_first_message_interruptions` on.
  - Copy the agent id into `.env`.
- [ ] **Step 4: `scripts/sync_agent.py`**: reads `.env`; prompt = `prompt.md` + `"\n\n## Personality\n"` + `personality.md`; calls `ElevenLabs(api_key=…).conversational_ai.agents.update(agent_id=…, conversation_config={"agent": {"prompt": {"prompt": prompt}}})`; prints `Synced prompt (N chars)`.
- [ ] **Step 5: Verify:** `python scripts/sync_agent.py` → `Synced prompt (…)`; the dashboard shows the new prompt **and the tools are still attached** (if the update dropped `tool_ids`, also send the tool ids in the update; note which in the README).
- [ ] **Step 6:** Commit `feat: agent prompt, tool schemas, sync script`, merge.

### Task A6: Demo seed vault

**Files:** Create `vault_seed/Me.md`, `vault_seed/Commitments.md`, `vault_seed/Daily/<3 dates>.md`, `scripts/reset_vault.py`

- [ ] **Step 1:** Seed content: `Me.md` (goals: ship the robot, gym 3×/week, less TikTok); `Commitments.md` with 4 items (2 done, 2 open, one overdue); 3 daily notes in the A1 template format with logs and TikTok opens. Date the daily notes relative to the demo day (rename them right before the demo).
- [ ] **Step 2:** `scripts/reset_vault.py [--yes]`: copies `vault_seed/` over `VAULT_PATH` after printing the target and asking `y/N` (skipped with `--yes`); keeps `VAULT_PATH/.obsidian/`.
- [ ] **Step 3: Verify:** run it, open `VAULT_PATH` in Obsidian → 3 daily notes, graph shows links.
- [ ] **Step 4:** Commit `feat: demo seed vault and reset script`, merge.

---

## Track B: Runtime (teammate)

### Task B1: Body (serial + fake)

**Files:** Create `brain/body.py`, `tests/test_body.py`

**Interfaces:**
- Produces (`brain.body`):
  - `MOODS = ("neutral", "happy", "angry", "sad", "tired", "listening", "thinking", "talking")`, `GESTURES = ("wave", "nod", "shake", "flex", "rest")`
  - `class Body(Protocol)`: `face(mood: str) -> None`, `move(gesture: str) -> None`, `on_button(cb: Callable[[], None]) -> None`, `close() -> None`
  - `class FakeBody`: `.log: list[str]` records `"FACE angry"` / `"MOVE nod"`; prints them too.
  - `class SerialBody(port: str, baud: int = 115200, serial_factory=serial.Serial)`: writes `f"{line}\n"`; a daemon reader thread calls the button callback on a `BTN` line.
  - `make_body(port: str | None) -> Body`: `FakeBody()` when `port` is falsy or opening fails (prints why).
  - Unknown mood → sends `neutral`; unknown gesture → ignored; write errors are caught and printed, never raised.

- [ ] **Step 1: Failing tests:** `test_fake_records_commands`; `test_unknown_mood_becomes_neutral`; `test_unknown_gesture_ignored`; `test_serial_write_error_swallowed` (a fake serial object whose `write` raises `OSError` → `face("happy")` doesn't raise); `test_button_line_calls_callback` (fake serial whose `readline` returns `b"BTN\n"` once → callback called within 1 s); `test_make_body_without_port_is_fake`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: body serial protocol with fake fallback`, merge.

### Task B2: Half-duplex audio

**Files:** Create `brain/audio.py`, `tests/test_audio.py`

**Interfaces:**
- Produces (`brain.audio`):
  - `class MuteClock(tail_s: float = 0.4, bytes_per_s: int = 32000)`: `extend(nbytes: int, now: float) -> None` (deadline = `max(deadline, now) + nbytes / bytes_per_s`), `muted(now: float) -> bool` (`now < deadline + tail_s`), `reset() -> None`.
  - `class HalfDuplexAudio(DefaultAudioInterface)`: `__init__(on_speaking_change: Callable[[bool], None] | None = None, clock: MuteClock | None = None)`. Overrides `start(input_callback)` (wraps the callback: while muted, pass `b"\x00" * len(chunk)` instead), `output(audio)` (extend the clock, then `super().output`), `interrupt()` (reset the clock, then `super().interrupt`). A daemon thread polls every 100 ms and calls `on_speaking_change(True/False)` on transitions.
  - Imports: `from elevenlabs.conversational_ai.default_audio_interface import DefaultAudioInterface`.

- [ ] **Step 1: Failing tests (MuteClock only; pure):** `test_not_muted_initially`; `test_one_second_of_audio_mutes_for_1_4s` (`extend(32000, now=0)` → `muted(1.3)` True, `muted(1.5)` False); `test_back_to_back_chunks_accumulate` (two 16000-byte chunks at t=0 → muted at 1.3); `test_gap_restarts_from_now` (chunk at t=0, chunk at t=10 → muted at 10.9, not at 11.5); `test_reset_unmutes`.
- [ ] **Step 2:** FAIL → **Step 3:** implement both classes → **Step 4:** PASS.
- [ ] **Step 5: Manual check** (after B5): the robot speaks a long sentence through the laptop speakers at normal volume and does not interrupt itself. If it does, raise `tail_s` to 0.8.
- [ ] **Step 6:** Commit `feat: half-duplex audio interface`, merge.

### Task B3: Controller

**Files:** Create `brain/controller.py`, `tests/test_controller.py`

**Interfaces:**
- Consumes: `Trigger` (0)
- Produces (`brain.controller`):
  - `class Controller(runner: Callable[[Trigger], None])`
  - `submit(trigger: Trigger) -> bool`: `False` (and prints `busy, dropped …`) when a conversation is running or one is already waiting; else enqueues and returns `True`. Thread-safe.
  - `busy: bool` property.
  - `run_forever(stop: threading.Event) -> None`: takes triggers one by one and calls `runner`; an exception from `runner` is printed and the loop continues.

- [ ] **Step 1: Failing tests:** `test_runs_submitted_trigger`; `test_submit_while_busy_is_dropped` (runner blocks on an Event; second `submit` → `False`); `test_runner_exception_does_not_kill_loop` (first runner call raises, second trigger still runs).
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat: single-conversation controller`, merge.

### Task B4: Events server, scheduler, iPhone Shortcut

**Files:** Create `brain/events.py`, `brain/scheduler.py`, `scripts/fake_events.py`, `tests/test_events.py`, `tests/test_scheduler.py`

**Interfaces:**
- Consumes: `Vault.log_phone` (A1), `Controller.submit` (B3), `Trigger`, `Config`
- Produces:
  - `brain.events.create_app(vault: Vault, controller: Controller, cooldown_min: int, clock: Callable[[], datetime] = datetime.now) -> FastAPI`, with routes per design §5.6. `POST /event` returns `{"logged": true, "count": n, "triggered": bool}`; `POST /trigger/{kind}` returns `{"triggered": bool}` and 404 for an unknown kind.
  - `brain.scheduler.due_briefings(now: datetime, times: dict[str, time], fired: dict[str, date]) -> list[str]`: kinds whose time has passed today and that haven't fired today.
  - `brain.scheduler.start_scheduler(controller: Controller, cfg: Config, stop: threading.Event) -> threading.Thread`: checks every 30 s and updates `fired` only when `submit` returned `True`.

- [ ] **Step 1: Failing tests** (`fastapi.testclient.TestClient`, a fake controller recording submits, `tmp_path` vault):
  - `test_event_logs_and_triggers`: POST `{"type": "app_open", "app": "TikTok"}` → 200, `count == 1`, `triggered` True, vault phone log has the entry.
  - `test_event_cooldown`: two events 2 min apart with `cooldown_min=10` → second is logged with `triggered` False; with `cooldown_min=0` → both trigger.
  - `test_event_logged_even_when_busy`: controller returns `False` → still logged, `triggered` False.
  - `test_bad_event_body_is_422`: missing `app`.
  - `test_manual_trigger` and `test_unknown_trigger_404`.
  - `test_due_briefings`: at 08:29 → `[]`; at 08:31 → `["morning"]`; after `fired={"morning": today}` → `[]`; at 20:05 with morning fired → `["evening"]`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5: `scripts/fake_events.py`** `[app] [--host localhost:8765]`: POSTs one app-open event and prints the JSON reply.
- [ ] **Step 6: iPhone Shortcut** (each phone): Shortcuts → Automation → New → App → TikTok, *Is Opened*, *Run Immediately* → action *Get Contents of URL*: `http://<laptop-ip>:8765/event`, Method POST, Request Body JSON `type = app_open`, `app = TikTok`. Laptop IP: `ipconfig getifaddr en0`. **Verify:** open TikTok → the server log shows the POST and the daily note gets the line. Write the steps into the README.
- [ ] **Step 7:** Commit `feat: event server, scheduler, fake events`, merge.

### Task B5: Conversation runner and entry point

**Files:** Create `brain/voice.py`, `brain/__main__.py`

**Interfaces:**
- Consumes: `build_dynamic_variables`, `first_message_for` (A3); `make_handlers`, `build_client_tools` (A4); `HalfDuplexAudio` (B2); `Controller` (B3); `create_app`, `start_scheduler` (B4); `make_body` (B1); `load_config` (0)
- Produces:
  - `brain.voice.run_conversation(cfg: Config, vault: Vault, body: Body, trigger: Trigger, *, text_mode: bool = False, max_seconds: int = 180) -> None`
  - CLI: `python -m brain [--text] [--trigger talk|morning|evening|app_open] [--app TikTok] [--no-body]`

- [ ] **Step 1: `run_conversation`:**
  - `config = ConversationInitiationData(dynamic_variables=build_dynamic_variables(...), conversation_config_override=override)`. `override = {"agent": {"first_message": msg}}` when `first_message_for` returns one, else `{}`. In text mode, also add `"conversation": {"text_only": True}`.
  - `Conversation(client, cfg.agent_id, requires_auth=True, audio_interface=None if text_mode else HalfDuplexAudio(on_speaking_change=…), config=config, client_tools=build_client_tools(make_handlers(vault, body)), callback_agent_response=print_agent, callback_user_transcript=print_user, callback_disconnect=lambda d: done.set())`.
  - Body: `face("listening")` at start; `talking` / `listening` from `on_speaking_change`; `face("neutral")` after the end.
  - Voice mode: `start_session()`, `done.wait(max_seconds)`, `end_session()`, `wait_for_session_end()`.
  - Text mode: after `start_session()`, read stdin lines and `send_user_message(line)` until the line is `/quit`, EOF, or `done` is set. Then end the session as above.
  - Imports: `from elevenlabs.client import ElevenLabs` and `from elevenlabs.conversational_ai.conversation import Conversation, ConversationInitiationData`.
  - Checked against the installed SDK (2.81.0): `start_session()` takes no arguments; `send_user_message(text: str)` exists; with `audio_interface=None` the SDK itself sets `text_only: True` at the top level of the override. So in text mode, first try **without** adding `"conversation": {"text_only": True}` yourself.
- [ ] **Step 2: `__main__`:**
  - `--text` runs exactly one `run_conversation(text_mode=True)` for `--trigger` / `--app` and exits.
  - Otherwise it builds the vault, body and `Controller(runner=lambda t: run_conversation(...))`, then starts:
    - uvicorn in a daemon thread (`uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=cfg.http_port))`)
    - the scheduler
    - `body.on_button(lambda: controller.submit(Trigger("talk")))`
    - a keyboard thread where Enter submits `Trigger("talk")`
  - Prints `Ready. Press Enter to talk. Events on :{port}`, then runs `controller.run_forever(stop)` until Ctrl-C.
- [ ] **Step 3: Verify, text mode:** `python -m brain --text`. Type "I had a call with Thomas, the servo is too weak and I need to order a bigger one by Monday". Expected: the agent logs it to the daily note, asks before saving the commitment, and the commitment appears after you say yes. Then run `python -m brain --text --trigger app_open --app TikTok` → the first message mentions TikTok. **If the agent replies with audio events or doesn't answer typed lines**, the text-only override location is wrong. Try `{"text_only": True}` at the override's top level (the SDK sets it there itself) and note the working variant in the code.
- [ ] **Step 4: Verify, voice mode:** `python -m brain --no-body`. Press Enter, have a 3-turn conversation, say goodbye → the session ends by itself and `Ready` is printed again. In a second terminal, `python scripts/fake_events.py TikTok` → the robot starts talking about TikTok.
- [ ] **Step 5:** Commit `feat: conversation runner and main entry`, merge.

---

## Track F: ESP32 body firmware (teammate + electronics)

### Task F1: Firmware

**Files:** Create `firmware/esp32_body/esp32_body.ino`, `firmware/README.md` (wiring: pins, OLED I2C address, servo power)

- [ ] **Step 1:** Wiring is set by the electronics person. **Servos run on a separate 5 V supply with a shared ground.** Record the pins in `firmware/README.md`.
- [ ] **Step 2:** Sketch: Serial at 115200, prints `READY` in `setup()`; reads lines; `FACE <mood>` switches the eye mood (map the 8 moods onto what the eyes library supports, e.g. `talking` = blinking/animated, `listening` = default eyes, `thinking` = looking up); `MOVE <gesture>` runs a short non-blocking servo sequence; the button (debounced, 50 ms) prints `BTN`. Unknown lines are ignored.
- [ ] **Step 3: Verify with the Arduino Serial Monitor:** `READY` on reset; typing each mood changes the face; each gesture moves the servos without resetting the board; pressing the button prints `BTN`.
- [ ] **Step 4: Verify with the brain:** set `BODY_PORT` (find it with `ls /dev/cu.usb*`), run `python -m brain`, press the button → a conversation starts; the face shows talking while the robot speaks.
- [ ] **Step 5:** Commit `feat: esp32 body firmware`, merge.

---

## Track C: Integration and demo (both)

### Task C1: End-to-end on the demo setup
- [ ] All devices on one phone's hotspot. Run `reset_vault.py`, open Obsidian on `VAULT_PATH` with the graph pane visible, start `python -m brain`.
- [ ] Run the full loop once: button talk → TikTok on the iPhone → evening trigger (`curl -X POST localhost:8765/trigger/evening`). Each step must land in the vault and move the face.
- [ ] Fix whatever breaks; commit `fix: …` per fix.

### Task C2: Prompt tuning in text mode
Run each scenario with `python -m brain --text`, compare the vault against the expected result, adjust `agent/prompt.md`, sync with `scripts/sync_agent.py`, and repeat until all pass:

| # | You type | Expected in the vault |
|---|---|---|
| 1 | "Met Sarah, she can lend us a mic tomorrow" | 1 log line; no commitment without asking |
| 2 | "I'll order the servo by Monday" → "yes" | commitment due next Monday |
| 3 | "I'll order the servo by Monday" → "no, forget it" | nothing saved |
| 4 | "Done with the servo order" | matching commitment ticked |
| 5 | "What did I say about Thomas?" | uses `search_notes`, answers from the vault, writes nothing |
| 6 | Evening trigger with 2 open commitments | asks about each, ticks the one you confirm |
| 7 | TikTok trigger, "I was just taking a break" | pushes back once, logs the reason |
| 8 | "Honestly I'm having a really rough day" | drops the act, supportive, no roast |

### Task C3: Demo
- [ ] Write a 5-minute script in `docs/demo.md` (story: morning promise → TikTok on stage → robot calls it out → evening review ticks/roasts → show the Obsidian graph). Rehearse it twice with `reset_vault.py` before each run.
- [ ] Record a backup video of one clean run.
- [ ] Prepare answers for the Q&A: privacy (vault stays local), why no real Screen Time (no API), how the tone stays safe.

---

## Phase 2 (only once C1 passes)
- `write_note` tool + `People/`, `Projects/`, `Ideas/` with `[[links]]` (avoid duplicates: `search_notes` before creating).
- Habit streaks (`Habits.md`, `flex` gesture on a streak).
- iPhone as the Mac's mic via Continuity, placed near the user.
- Wake word if a mic frees up.
