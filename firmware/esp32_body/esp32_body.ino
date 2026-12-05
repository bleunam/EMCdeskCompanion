// EMC Desk Companion: ESP32 body firmware (Arduino Nano ESP32).
//
// The laptop sends newline-terminated commands over USB serial (115200):
//   FACE <neutral|happy|angry|sad|tired|listening|thinking|talking>
//   MOVE <wave|nod|shake|flex|rest>
// The board sends: READY on boot, BTN when the button is pressed.
// Lines starting with "#" are human-readable info; the brain ignores them.
//
// Extra commands (testing / calibration, not used by the brain):
//   PING                      -> READY
//   LOOK <x> <y>              eyes look somewhere, -100..100, for 5 s
//   EAR <id> <0-1023>         raw position for one servo
//   SERVO SCAN                look for servos 1 and 2 (also tries swapped TX/RX)
//   SERVO READ <id>           print the current raw position
//   SERVO TORQUE <id|ALL> <ON|OFF>
//   SERVO SETID <old> <new>   change a servo id (only that servo plugged in!)
//   HELP
//
// Arduino IDE: board "Arduino Nano ESP32", Tools > Pin Numbering > "By GPIO number (legacy)".
// Libraries: "Adafruit ST7735 and ST7789 Library" + "Adafruit GFX Library".

#include "config.h"
#include "scs_bus.h"
#include "ears.h"
#include "face.h"

ScsBus bus(Serial0);  // Serial0 = hardware UART, pins set in config.h
Ears ears(bus);
Face face;

String line;
bool btnLast = HIGH;
bool btnStable = HIGH;
uint32_t btnChangedAt = 0;

void scanServos() {
  const uint8_t ids[2] = {EAR_LEFT_ID, EAR_RIGHT_ID};
  bool found[2];
  int n = bus.detect(ids, 2, found);
  Serial.printf("# servos: id%d %s, id%d %s, wiring %s\n",
                ids[0], found[0] ? "ok" : "missing",
                ids[1], found[1] ? "ok" : "missing",
                n == 0 ? "? (batteries on?)" : (bus.swapped() ? "TX/RX swapped" : "normal"));
}

void printHelp() {
  Serial.println(F("# FACE <neutral|happy|angry|sad|tired|listening|thinking|talking>"));
  Serial.println(F("# MOVE <wave|nod|shake|flex|rest>"));
  Serial.println(F("# PING | LOOK <x> <y> | EAR <id> <0-1023>"));
  Serial.println(F("# SERVO SCAN | SERVO READ <id> | SERVO TORQUE <id|ALL> <ON|OFF> | SERVO SETID <old> <new>"));
}

// Splits "A B C" into words; returns the count.
int split(const String& s, String* out, int max) {
  int n = 0, i = 0;
  while (i < (int)s.length() && n < max) {
    while (i < (int)s.length() && s[i] == ' ') i++;
    int j = i;
    while (j < (int)s.length() && s[j] != ' ') j++;
    if (j > i) out[n++] = s.substring(i, j);
    i = j;
  }
  return n;
}

void handleServo(String* w, int n) {
  String sub = n > 1 ? w[1] : "";
  sub.toUpperCase();
  if (sub == "SCAN") {
    scanServos();
  } else if (sub == "READ" && n >= 3) {
    int id = w[2].toInt();
    int pos = bus.readPos(id);
    if (pos < 0) Serial.printf("# servo %d: no answer\n", id);
    else Serial.printf("# servo %d: position %d\n", id, pos);
  } else if (sub == "TORQUE" && n >= 4) {
    String who = w[2], onoff = w[3];
    who.toUpperCase();
    onoff.toUpperCase();
    bool on = onoff == "ON";
    uint8_t id = who == "ALL" ? 0xFE : (uint8_t)who.toInt();
    bool ok = bus.torque(id, on);
    Serial.printf("# torque %s %s%s\n", who.c_str(), on ? "on" : "off", ok ? "" : " (no answer)");
  } else if (sub == "SETID" && n >= 4) {
    int oldId = w[2].toInt(), newId = w[3].toInt();
    if (oldId < 0 || oldId > 253 || newId < 0 || newId > 253) {
      Serial.println(F("# ids must be 0..253"));
      return;
    }
    bool ok = bus.setId(oldId, newId);
    Serial.printf("# setid %d -> %d: %s\n", oldId, newId, ok ? "ok" : "FAILED (servo plugged in? batteries on?)");
  } else {
    printHelp();
  }
}

void handleLine(String s) {
  s.trim();
  if (s.length() == 0) return;
  String w[4];
  int n = split(s, w, 4);
  String cmd = w[0];
  cmd.toUpperCase();
  String arg = n > 1 ? w[1] : "";
  arg.toLowerCase();

  if (cmd == "FACE") {
    face.setMood(arg) || face.setMood("neutral");  // unknown mood -> neutral
  } else if (cmd == "MOVE") {
    ears.play(arg);  // unknown gesture -> ignored
  } else if (cmd == "PING") {
    Serial.println("READY");
  } else if (cmd == "LOOK" && n >= 3) {
    face.look(w[1].toInt(), w[2].toInt());
  } else if (cmd == "EAR" && n >= 3) {
    ears.raw(w[1].toInt(), w[2].toInt());
  } else if (cmd == "SERVO") {
    handleServo(w, n);
  } else if (cmd == "HELP") {
    printHelp();
  }
  // Anything else is ignored, as the protocol requires.
}

void readSerial() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n' || c == '\r') {
      if (line.length()) handleLine(line);
      line = "";
    } else if (line.length() < 64) {
      line += c;
    }
  }
}

void readButton(uint32_t now) {
  bool v = digitalRead(BTN_PIN);
  if (v != btnLast) {
    btnLast = v;
    btnChangedAt = now;
  }
  if (now - btnChangedAt >= DEBOUNCE_MS && v != btnStable) {
    btnStable = v;
    if (btnStable == LOW) Serial.println("BTN");  // pressed (pull-up -> LOW)
  }
}

void setup() {
  Serial.begin(USB_BAUD);

  pinMode(BTN_GND, OUTPUT);
  digitalWrite(BTN_GND, LOW);
  pinMode(BTN_PIN, INPUT_PULLUP);

  face.begin();

  bus.begin(BUS_BAUD, BUS_RX, BUS_TX);
  delay(50);
  scanServos();
  ears.begin();

  Serial.println("READY");
}

void loop() {
  uint32_t now = millis();
  readSerial();
  readButton(now);
  ears.update(now);
  face.update(now);
}
