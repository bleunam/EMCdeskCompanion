# EMC Desk Companion

**A desk robot that runs your second brain and won't let you lie to yourself.**

You talk to it during the day. It turns what you say into a clean Obsidian vault, remembers what you promised, notices when you open Instagram instead of working, and calls you out, with a face, ears and a voice.

**Team Munchner Frenchies** · Personal Companion track · KA:IGNITE 2026, KIT nova makerspace, Karlsruhe

<p align="center">
  <img src="docs/images/robot-front.jpg" width="420" alt="The EMC Desk Companion robot: white 3D-printed body, blue eyes on a screen, LCD mouth lit blue, two ears">
</p>

## 🎬 Demo video

**▶ [Watch the 2-minute demo on YouTube](https://youtu.be/qo4uN7lC4Os)**

## The problem

We all have the same day: too many things at once, a notes app nobody keeps up to date, goals we set on Monday and forget by Wednesday, and a phone that eats the gaps. Productivity apps are easy to ignore. A friend at your desk who asks "you said you'd order the servo, did you?" is not.

## What it does

We focused on three things:

1. **Multitasking without losing track.** You just talk while you work. The robot logs what you did, what you decided and what you promised, so nothing has to be written down by hand.
2. **A second brain that is easy and efficient.** Everything lands as clean Markdown in your Obsidian vault: a daily note with a timestamped log, a list of commitments with due dates, a profile of what matters to you, all linked so the Obsidian graph grows on its own.
3. **A coach for your goals.** It remembers your commitments and holds you to them. It starts conversations by itself:
   - **Morning briefing:** your top three for the day, from your open commitments and yesterday's notes.
   - **Phone events:** open Instagram and an iPhone Shortcut pings the robot, which turns angry and asks why ("Instagram again, 4th time today. The servo is still not ordered.").
   - **Evening review:** what got done, what didn't, with today's real phone counts; it moves deadlines with you when that's honest.

It teases excuses, never the person, and drops the act and becomes supportive when you say you're having a rough day.

## The body

<p align="center">
  <img src="docs/images/robot-back.jpg" width="260" alt="Back of the robot with screws and the talk button">
  <img src="docs/images/robot-top-ears.jpg" width="260" alt="Top view showing the two ears on their servos">
  <img src="docs/images/electronics-servos.jpg" width="340" alt="ESP32, Waveshare servo board and two SCS0009 servos on the bench">
</p>

- **Eyes:** a 1.8" TFT screen with animated eyes ([FluxGarage RoboEyes](https://github.com/FluxGarage/RoboEyes)), coloured by mood.
- **Mouth:** a 1602 RGB LCD whose shapes and backlight follow the mood, and which animates while the robot speaks.
- **Ears:** two Feetech SCS0009 serial servos. They nod when it's happy, shake when it's angry and droop when it's sad.
- **Talk button** on the back.
- **Arduino Nano ESP32** drives all of it, receiving short commands (`FACE angry`, `MOVE shake`, `TALK 1`) from the laptop over USB.
- **Shell:** designed in Fusion 360 and 3D-printed in PLA during the hackathon ([3D files](3Dbody/)).

Moods: neutral, happy, angry, sad, tired, listening, thinking, talking.

→ Wiring diagram, pinout, protocol and libraries: [firmware/README.md](firmware/README.md)

## How it works

```mermaid
flowchart LR
    PHONE["iPhone Shortcut<br/>'Instagram opened'"] -- "HTTP POST /event" --> BRAIN
    KEY["Talk button / keyboard"] --> BRAIN
    CLOCK["Scheduler<br/>morning / evening"] --> BRAIN
    subgraph LAPTOP["Laptop"]
      BRAIN["Python brain<br/>(one conversation at a time)"]
      VAULT[("Obsidian vault<br/>Markdown")]
      BRAIN <-- "client tools<br/>read / write notes" --> VAULT
    end
    BRAIN <-- "voice over websocket<br/>+ context + tool calls" --> EL["ElevenLabs Agent<br/>speech-to-text · Claude Haiku · voice"]
    BRAIN -- "USB serial<br/>FACE / MOVE / TALK" --> BODY["ESP32 body<br/>eyes · mouth · ears"]
    BODY -- "BTN" --> BRAIN
```

1. Something triggers a conversation: the button, a phone event, or the morning/evening schedule.
2. The brain reads the vault and builds the context for this conversation: your profile, open commitments, today's and yesterday's notes, and why the conversation started.
3. It opens a voice conversation with the **ElevenLabs agent** and sets the opening line for that trigger.
4. While you talk, the agent calls **tools** that run locally on the laptop and write to Obsidian, and sets the robot's mood, which the ESP32 turns into eyes, mouth and ears.

### Why ElevenLabs Agents is at the heart of it

The ElevenLabs Conversational AI agent is the robot's voice and its conversational brain. It handles the whole real-time loop in one place: speech-to-text, the LLM (Claude Haiku 5.5, fast enough for natural turn-taking), and a natural, expressive text-to-speech voice ("Wyman", a relaxed conversational library voice that fits the tough-coach character). That gave us a fluid spoken conversation in a hackathon weekend instead of stitching three APIs and handling turn-taking ourselves.

What we built on top of it:

- **9 client tools executed locally:** `log_to_daily`, `add_commitment`, `complete_commitment`, `reschedule_commitment`, `search_notes`, `read_note`, `update_profile`, `log_briefing`, `set_mood`. The agent decides what is worth saving; the laptop writes the Markdown. Your notes never leave your machine except as conversation context.
- **Dynamic variables** injected at the start of each conversation (`now`, `trigger`, `profile`, `open_commitments`, `today`, `yesterday`), so the agent knows your day before it says a word.
- **Per-trigger first message** override, so the robot opens differently for the morning briefing, the evening review or the 4th Instagram open.
- **`set_mood`** links the voice to the body: when the agent gets angry, proud or sad, the face and ears follow.
- **End call** tool, so the robot hangs up by itself once the point is made.
- **Prompt and personality as code:** [`agent/prompt.md`](agent/prompt.md), [`agent/personality.md`](agent/personality.md) and [`agent/tools.json`](agent/tools.json) are the source of truth, pushed to the agent with `scripts/sync_agent.py` and `scripts/sync_tools.py`.
- **Half-duplex audio with a noise gate:** the mic is muted while the robot speaks, and room chatter below a threshold is ignored, so it works in a noisy makerspace.

## Built during the hackathon

<p align="center">
  <img src="docs/images/printing-plates.jpg" width="220" alt="Front and back plates and ears printing on a Prusa Core One">
  <img src="docs/images/printing-body.jpg" width="220" alt="Main body shell printing">
  <img src="docs/images/assembled-shell.jpg" width="220" alt="Assembled shell with screws">
  <img src="docs/images/prototype-wiring.jpg" width="220" alt="First prototype: ESP32, screen and servo wired on the table">
</p>

From breadboard prototype to printed, assembled robot in three days: Fusion 360 design, Prusa Core One prints, wiring and soldering at the makerspace, ESP32 firmware, and a Python brain with tests (`pytest`).

## What's next

Our first step toward a real product: **a device you set up next to your Obsidian vault and leave on your desk.**

- **A built-in microphone.** We had none for the robot during the event (we asked at the parts desk more than five times and searched among participants), so today it listens through the laptop's mic.
- **A Raspberry Pi inside the body** that becomes the computer: the brain runs on the robot itself, no laptop needed.
- Real screen-time data instead of app-open events, a camera to notice when you're scrolling, and messages on the LCD (`SAY` is already in the firmware).

## Repository

| Folder | Contents |
|---|---|
| [`brain/`](brain/) | Python brain: vault, context, tools, voice, controller, events, scheduler, body link |
| [`agent/`](agent/) | ElevenLabs agent prompt, personality and tool definitions |
| [`firmware/`](firmware/) | ESP32 firmware, hardware tests, wiring and protocol |
| [`3Dbody/`](3Dbody/) | STL / 3MF files of the printed body |
| [`vault_seed/`](vault_seed/) | Demo Obsidian vault with a few days of history |
| [`scripts/`](scripts/) | Agent sync, demo vault reset, fake phone events |
| [`tests/`](tests/) | Python tests |
| [`docs/`](docs/) | [Setup and usage](docs/setup.md), [design](docs/design.md), [build plan](docs/plan.md) |

**Run it:** see [docs/setup.md](docs/setup.md) (Python 3.12, an ElevenLabs API key and agent, optional ESP32 on USB). `python -m brain --text` runs a typed conversation with no hardware at all.

## Team

Munchner Frenchies:

- Côme Degy
- Elsa Lassus
- Manuel Giordana pi

## Credits

[ElevenLabs Agents](https://elevenlabs.io/conversational-ai) (voice and conversation) · Claude Haiku (LLM inside the agent) · [Obsidian](https://obsidian.md) · [FluxGarage RoboEyes](https://github.com/FluxGarage/RoboEyes) · Adafruit ST7735 / GFX / BusIO · DFRobot_RGBLCD1602 · Feetech SCS servos · KIT nova makerspace and the KA:IGNITE team.
