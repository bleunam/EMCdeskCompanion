#include "face.h"
#include "config.h"

namespace {
constexpr int W = 160, H = 128;  // landscape
constexpr int EYE_GAP = 72;      // distance between eye centres
constexpr uint16_t BG = ST77XX_BLACK;
constexpr uint16_t BLINK_MS = 160;

float approach(float v, float target, float k) { return v + (target - v) * k; }
}  // namespace

Face::Face() : tft_(TFT_CS, TFT_DC, TFT_RST), canvas_(W, H) {}

void Face::begin() {
  tft_.initR(TFT_TAB);
  tft_.setSPISpeed(TFT_SPI_HZ);
  tft_.setRotation(TFT_ROTATION);
  tft_.fillScreen(BG);
  targetFor(mood_, tgt_);
  cur_ = tgt_;
  cur_.h = 2;  // eyes open at boot
  nextBlink_ = millis() + 1500;
}

void Face::targetFor(const String& m, Params& p) {
  p = Params{44, 50, 12, 0, 0, 0, 0, 0, 0, 0, 0, 220, 255};  // neutral, cyan
  talking_ = false;
  wander_ = true;
  if (m == "happy") {
    p.w = 46; p.h = 48; p.happy = 1;
    p.cr = 255; p.cg = 210; p.cb = 0;
  } else if (m == "angry") {
    p.h = 44; p.angry = 1; p.lookY = 2;
    p.cr = 255; p.cg = 40; p.cb = 30;
    wander_ = false;
  } else if (m == "sad") {
    p.w = 42; p.h = 46; p.sad = 1; p.lookY = 10;
    p.cr = 60; p.cg = 110; p.cb = 255;
  } else if (m == "tired") {
    p.tired = 1; p.lookY = 6;
    p.cr = 0; p.cg = 120; p.cb = 150;
  } else if (m == "listening") {
    p.w = 50; p.h = 56; p.r = 14;
    p.cr = 0; p.cg = 255; p.cb = 180;
  } else if (m == "thinking") {
    p.w = 42; p.h = 48; p.squint = 1; p.lookX = 16; p.lookY = -14;
    p.cr = 180; p.cg = 120; p.cb = 255;
    wander_ = false;
  } else if (m == "talking") {
    talking_ = true;
  }
}

bool Face::setMood(const String& mood) {
  static const char* const KNOWN[] = {"neutral", "happy", "angry", "sad",
                                      "tired", "listening", "thinking", "talking"};
  for (const char* k : KNOWN) {
    if (mood == k) {
      mood_ = mood;
      targetFor(mood_, tgt_);
      lookUntil_ = 0;
      wanderX_ = wanderY_ = 0;
      return true;
    }
  }
  return false;
}

void Face::look(int x, int y) {
  tgt_.lookX = constrain(x, -100, 100) * 0.22f;  // up to ~22 px sideways
  tgt_.lookY = constrain(y, -100, 100) * 0.16f;  // up to ~16 px up/down
  wanderX_ = wanderY_ = 0;
  lookUntil_ = millis() + 5000;
}

void Face::drawEye(int side, float blink, float talk) {
  const Params& p = cur_;
  const float cx = W / 2 + (side == 0 ? -EYE_GAP / 2 : EYE_GAP / 2);
  float ew = p.w;
  float eh = p.h * blink * talk * (side == 1 ? 1.0f - 0.35f * p.squint : 1.0f);
  if (eh < 2) eh = 2;
  const float x = cx - ew / 2 + p.lookX + wanderX_;
  const float y = H / 2 - eh / 2 + p.lookY + wanderY_;
  const int r = (int)min(p.r, min(ew, eh) / 2);
  const uint16_t col = tft_.color565((uint8_t)p.cr, (uint8_t)p.cg, (uint8_t)p.cb);

  canvas_.fillRoundRect(x, y, ew, eh, r, col);

  // Highlight dot, only when the eye is open enough.
  if (eh > 24 && p.happy < 0.5f) canvas_.fillCircle(x + ew * 0.28f, y + eh * 0.25f, 4, ST77XX_WHITE);

  // Inner side of each eye faces the middle of the screen.
  const float innerX = side == 0 ? x + ew + 1 : x - 1;
  const float outerX = side == 0 ? x - 1 : x + ew + 1;
  const float top = y - 1;

  if (p.tired > 0.01f) canvas_.fillRect(x - 1, top, ew + 2, eh * 0.45f * p.tired + 1, BG);
  if (p.angry > 0.01f)
    canvas_.fillTriangle(outerX, top, innerX, top, innerX, top + eh * 0.6f * p.angry, BG);
  if (p.sad > 0.01f)
    canvas_.fillTriangle(innerX, top, outerX, top, outerX, top + eh * 0.55f * p.sad, BG);
  if (p.happy > 0.01f) {
    // A black pill rising from below turns the eye into a smiling arc.
    const float cutTop = y + eh * (1.0f - 0.6f * p.happy);
    canvas_.fillRoundRect(x - 6, cutTop, ew + 12, eh, (int)(eh / 2), BG);
  }
}

void Face::render(uint32_t now) {
  // Blink: close then open over BLINK_MS.
  float blink = 1.0f;
  if (blinking_) {
    float t = (now - blinkStart_) / (float)BLINK_MS;
    if (t >= 1.0f) {
      blinking_ = false;
      uint32_t base = mood_ == "tired" ? 1800 : 2500;
      nextBlink_ = now + base + random(0, 3500);
    } else {
      blink = t < 0.5f ? 1.0f - t * 1.9f : (t - 0.5f) * 1.9f + 0.05f;
    }
  } else if ((int32_t)(now - nextBlink_) >= 0) {
    blinking_ = true;
    blinkStart_ = now;
  }

  // Talking: eyes bounce a little.
  float talk = talking_ ? 0.9f + 0.14f * fabsf(sinf(now * 0.012f)) : 1.0f;

  canvas_.fillScreen(BG);
  drawEye(0, blink, talk);
  drawEye(1, blink, talk);
  tft_.drawRGBBitmap(0, 0, canvas_.getBuffer(), W, H);
}

void Face::update(uint32_t now) {
  if (now - lastFrame_ < FRAME_MS) return;
  lastFrame_ = now;

  // An explicit LOOK expires after a few seconds.
  if (lookUntil_ && (int32_t)(now - lookUntil_) >= 0) {
    lookUntil_ = 0;
    Params fresh;
    bool wasTalking = talking_;
    targetFor(mood_, fresh);
    talking_ = wasTalking;
    tgt_.lookX = fresh.lookX;
    tgt_.lookY = fresh.lookY;
  }

  // Idle glances.
  if (wander_ && !lookUntil_ && (int32_t)(now - nextWander_) >= 0) {
    wanderX_ = random(-12, 13);
    wanderY_ = random(-7, 8);
    if (random(0, 3) == 0) wanderX_ = wanderY_ = 0;
    nextWander_ = now + 1500 + random(0, 2500);
  }

  const float k = 0.28f;
  cur_.w = approach(cur_.w, tgt_.w, k);
  cur_.h = approach(cur_.h, tgt_.h, k);
  cur_.r = approach(cur_.r, tgt_.r, k);
  cur_.lookX = approach(cur_.lookX, tgt_.lookX, k);
  cur_.lookY = approach(cur_.lookY, tgt_.lookY, k);
  cur_.angry = approach(cur_.angry, tgt_.angry, k);
  cur_.sad = approach(cur_.sad, tgt_.sad, k);
  cur_.tired = approach(cur_.tired, tgt_.tired, k);
  cur_.happy = approach(cur_.happy, tgt_.happy, k);
  cur_.squint = approach(cur_.squint, tgt_.squint, k);
  cur_.cr = approach(cur_.cr, tgt_.cr, k);
  cur_.cg = approach(cur_.cg, tgt_.cg, k);
  cur_.cb = approach(cur_.cb, tgt_.cb, k);

  render(now);
}
