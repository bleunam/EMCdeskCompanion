# ESP32 firmware: the robot's body

The laptop does all the heavy work (voice, AI, Obsidian vault). The Arduino Nano ESP32 receives short commands over USB, draws the eyes on the TFT screen, the mouth on the 1602 RGB LCD, moves the two ears (SCS0009 serial servos through a Waveshare driver board) and reports button presses.

```
firmware/
  esp32_body/          the final program (open esp32_body.ino: each file is a tab)
    esp32_body.ino     main loop: setup, commands from the PC, button
    config.h           ALL settings: pins, mood colours, screen, LCD, ears, MODE_TEST
    face.cpp/.h        the eyes on the TFT (FluxGarage RoboEyes library)
    ears.cpp/.h        the ears: gestures in %, rate-limited steps
    mouth.cpp/.h       the mouth on the LCD: shapes, talking animation, messages
  tests/
    face_test/         screen only
    lcd_test/          LCD only (mouths, scrolling, talking)
    servo_test/        servos only ("1 512") + changementIDservo (sets a servo's ID)
  tools/
    body_console.py    drive the robot from the PC without the brain
```

## Hardware

| Part | Role |
|---|---|
| Arduino Nano ESP32 (on a Nano Connector Carrier, switch on 3V3) | the body's controller, USB serial to the laptop |
| 1.8" TFT ST7735 (128 × 160, landscape) | animated eyes |
| DFRobot 1602 RGB LCD (I2C) | mouth, with a mood-coloured backlight |
| 2 × Feetech SCS0009 serial servos + Waveshare Bus Servo Adapter (A) | the two ears |
| Push button | "talk" button |
| 4 × AA batteries (4.8–6 V) + switch | servo power |

## Wiring

```mermaid
flowchart LR
    PC["Laptop<br/>(brain)"] -- "USB-C: power + commands" --> ESP["Arduino Nano ESP32"]
    ESP -- "SPI: D13 SCK, D11 COPI,<br/>D10 CS, D9 DC, D8 RES, 3V3, GND" --> TFT["1.8&quot; TFT<br/>eyes"]
    ESP -- "I2C: A4 SDA, A5 SCL, 3V3, GND" --> LCD["1602 RGB LCD<br/>mouth"]
    ESP -- "D2 input, D3 driven LOW" --> BTN["Push button"]
    ESP -- "UART: D1 TX, D0 RX, GND" --> WS["Waveshare servo<br/>driver (jumpers on A)"]
    BAT["4 × AA (4.8–6 V)"] -- "switch → DC+ / DC−" --> WS
    WS -- "servo bus" --> S1["SCS0009 ID 1<br/>left ear"]
    S1 -- "daisy chain" --> S2["SCS0009 ID 2<br/>right ear"]
```

| Nano ESP32 | To | Note |
|---|---|---|
| 3V3 | TFT VCC | **not** VBUS or VIN |
| GND | TFT GND | |
| D13 (SCK) | TFT SCL | |
| D11 (COPI) | TFT SDA | |
| D10 | TFT CS | |
| D9 | TFT DC | |
| D8 | TFT RES | |
| D2 | Button pin 1 | `INPUT_PULLUP` |
| D3 | Button pin 4 (diagonal) | output LOW = button ground |
| D1 (TX) | Waveshare TX (UART) | |
| D0 (RX) | Waveshare RX (UART) | |
| GND (2nd pin) | Waveshare GND (UART) | common ground required |
| A4 (SDA) | LCD SDA | I2C, RGB address `0x2D` (text `0x3E`, handled by the library) |
| A5 (SCL) | LCD SCL | |
| 3V3 | LCD VCC | |
| GND | LCD GND | |

Power: two separate circuits. The laptop powers the ESP32 over USB; 4 AA batteries (4.8–6 V) go through a switch to the Waveshare board's green DC+/DC− terminal and power the servos. **Never 9 or 12 V** on that terminal. Power on: USB first, then batteries; power off: batteries first, then USB.

## Protocol (contract with the brain, `brain/body.py`)

USB serial, 115200 baud, one command per line.

| PC → ESP32 | Values |
|---|---|
| `FACE <mood>` | `neutral` `happy` `angry` `sad` `tired` `listening` `thinking` `talking` (unknown → `neutral`) |
| `MOVE <gesture>` | `wave` `nod` `shake` `flex` `rest` (unknown → ignored) |
| `TALK <1\|0>` | robot starts / stops talking: eyes bounce and the mouth animates on top of the mood. Any `FACE` resets it (except `FACE talking`) |
| `SAY <text>` | message on the LCD for 4 s, then back to the mouth (ready on the ESP32, not sent by the brain yet) |

| ESP32 → PC | When |
|---|---|
| `READY` | at boot (and in reply to `PING`) |
| `BTN` | button pressed |
| `# ...` | info for humans; ignored by the brain |

Extra commands (not used by the brain): `LOOK <N|NE|E|SE|S|SW|W|NW|C>`, `LAUGH`, `CONFUSED`, `BLINK`, `ROT` (rotate 180°), `MIRE` (test pattern), `POS`, `MOUTH <name>`, `PING`, `HELP`.

With `MODE_TEST` enabled in `config.h`: `<id> <position>`, e.g. `1 512` (0–1023, without the UP/DOWN limits, to find them).

## The face

The eyes (TFT) and the mouth (LCD) follow the `FACE` sent by the brain. The mood colour is shared by the eyes and the LCD backlight.

| `FACE` | Mouth | Colour |
|---|---|---|
| `neutral` | flat line | cyan |
| `happy` | smile | yellow |
| `angry` | teeth | red |
| `sad` | frown | blue |
| `tired` | asleep (zZz) | dark teal |
| `listening` | round "oh" | aqua |
| `thinking` | sceptical, sideways | purple |
| `talking` | neutral + talking | cyan |

- **Transition:** the mouth closes for 0.12 s before showing the new mood; the backlight fades to the new colour in 0.4 s.
- **Talking** (`TALK 1` or `FACE talking`): the mouth alternates randomly between the mood's mouth and three openings every 0.11–0.22 s, so an angry robot talks with its angry mouth.
- **Boot:** "Hi there! / Waking up..." for 2.5 s. **Button:** "I'm listening" for 2 s (and `BTN` to the brain).

Mouth shapes live in the `FORMES` and `PAROLE` tables in `mouth.cpp` (2 lines of 16 characters each). Messages, durations and the LCD address are in `config.h`.

## The ears

Each ear has three raw positions (0–1023) in `config.h`: centre (rest), up, down. Gestures are written in % in `ears.cpp` (100 = up, 0 = centre, −100 = down), so they follow automatically if the limits change. The ears never go past their limits.

| Gesture | Movement | Triggered by the agent's `set_mood` |
|---|---|---|
| `nod` | both ears flap together | `happy` |
| `shake` | ears alternate | `angry` |
| `wave` | left ear waves alone | |
| `flex` | ears up for 1.5 s, then back | |
| `rest` | both ears droop forward (≈ 0.75 s) and stay down until the next non-sad `FACE` | `sad` |

Movement is rate-limited: every 20 ms an ear moves at most 10 units toward its target (≈ 150°/s), so the servos never jump.

## Build and flash (Arduino IDE)

1. **Board:** Arduino Nano ESP32.
2. **Tools → Pin Numbering → By GPIO number (legacy)** (the build stops with a reminder otherwise).
3. **Libraries** (Library Manager):
   - [FluxGarage RoboEyes](https://github.com/FluxGarage/RoboEyes) for the animated eyes
   - Adafruit ST7735 and ST7789 Library, with Adafruit GFX and Adafruit BusIO, for the TFT
   - DFRobot_RGBLCD1602 for the LCD mouth
4. Open `firmware/esp32_body/esp32_body.ino`, upload.
5. Serial monitor at 115200, line ending "Newline": you see `READY`. Type `HELP`.

Tested with ESP32 core 2.0.18, RoboEyes 1.1.1, Adafruit ST7735 1.12.0, DFRobot_RGBLCD1602 2.0.1. The `"DEFAULT" redefined` warning comes from RoboEyes and is harmless.

If the LCD shows text but the backlight colour never changes, the RGB address is wrong: ours is `0x2D`, other versions use `0x60` or `0x6B` (`LCD_RGB_ADDR` in `config.h`).

## Test from the PC

```bash
pip install pyserial
python firmware/tools/body_console.py
```

Type `happy`, `nod`, `demo` (every face then every gesture) or a raw command (`LOOK NE`, `SAY Hello|you`, `MOUTH rire`). Close the Arduino serial monitor first: only one program can open the port.

## Connect to the brain

The brain opens the port set in `BODY_PORT` in `.env` (`COMx` on Windows, `/dev/cu.usbmodem…` on macOS). Close the console and the serial monitor before starting the brain.
